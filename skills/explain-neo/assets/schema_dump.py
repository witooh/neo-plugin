#!/usr/bin/env python3
"""Apply every *.up.sql in a throwaway Postgres container and dump the resulting schema as JSON.

Usage: schema_dump.py --migrations <dir> --out schema.json [--repo <repo-root>] [--image postgres:18-alpine]

The image defaults to the Postgres image named in the repo's compose file. Needs a running Docker.
The container publishes no port and is always removed. Exit 0 ok, 1 a migration failed, 2 setup problem.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time

SYS = "n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg\\_%'"
Q_COLS = f"""SELECT json_build_array(n.nspname, c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
 NOT a.attnotnull, COALESCE(pg_get_expr(d.adbin, d.adrelid), ''))
 FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
 LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 WHERE c.relkind IN ('r','p') AND NOT c.relispartition AND a.attnum>0 AND NOT a.attisdropped AND {SYS}
 ORDER BY n.nspname, c.relname, a.attnum"""
Q_CONS = f"""SELECT json_build_array(n.nspname, c.relname, con.contype, pg_get_constraintdef(con.oid),
 (SELECT json_agg(att.attname ORDER BY k.ord) FROM unnest(con.conkey) WITH ORDINALITY k(num,ord)
   JOIN pg_attribute att ON att.attrelid=con.conrelid AND att.attnum=k.num),
 fn.nspname, fc.relname,
 (SELECT json_agg(att.attname ORDER BY k.ord) FROM unnest(con.confkey) WITH ORDINALITY k(num,ord)
   JOIN pg_attribute att ON att.attrelid=con.confrelid AND att.attnum=k.num),
 con.confdeltype)
 FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
 LEFT JOIN pg_class fc ON fc.oid=con.confrelid LEFT JOIN pg_namespace fn ON fn.oid=fc.relnamespace
 WHERE con.contype IN ('p','u','f','c') AND NOT c.relispartition AND {SYS}
 ORDER BY n.nspname, c.relname, con.contype, con.conname"""
Q_IDX = f"""SELECT json_build_array(n.nspname, c.relname, pg_get_indexdef(i.indexrelid))
 FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid JOIN pg_class ic ON ic.oid=i.indexrelid
 JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE NOT c.relispartition AND {SYS} AND NOT EXISTS (SELECT 1 FROM pg_constraint x WHERE x.conindid=i.indexrelid)
 ORDER BY n.nspname, c.relname, ic.relname"""
Q_ENUM = f"""SELECT json_build_array(t.typname, json_agg(e.enumlabel ORDER BY e.enumsortorder))
 FROM pg_type t JOIN pg_enum e ON e.enumtypid=t.oid JOIN pg_namespace n ON n.oid=t.typnamespace
 WHERE {SYS} GROUP BY t.typname"""
Q_TRG = f"""SELECT json_build_array(n.nspname, c.relname, pg_get_triggerdef(t.oid))
 FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE NOT t.tgisinternal AND {SYS} ORDER BY n.nspname, c.relname, t.tgname"""
Q_VIEW = f"""SELECT json_build_array(n.nspname, c.relname) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE c.relkind IN ('v','m') AND {SYS} ORDER BY n.nspname, c.relname"""
CAST = r"::(?:character varying|timestamp with(?:out)? time zone|double precision|[a-z_]+)(?:\([\d,]+\))?(?:\[\])?"
DEL = {"c": "CASCADE", "n": "SET NULL", "d": "SET DEFAULT", "r": "RESTRICT", "a": ""}


def sh(*cmd, **kw):
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def compose_image(repo):
    for pat in ("docker-compose*.y*ml", "compose*.y*ml"):
        for f in sorted(glob.glob(os.path.join(repo, pat))):
            m = re.search(r"image:\s*[\"']?(\S*postgres:[^\s\"']+)", open(f, encoding="utf-8").read())
            if m:
                return m.group(1)
    return "postgres:17-alpine"


def short_type(t):
    t = re.sub(r"\b(time|timestamp)(\(\d\))? with time zone", r"\1tz\2", t)
    t = re.sub(r"\b(time|timestamp)(\(\d\))? without time zone", r"\1\2", t)
    return t.replace("character varying", "varchar").replace("character(", "char(")


def short_default(s):
    return re.sub(r"nextval\('([^']+)'\)", r"nextval(\1)", re.sub(CAST, "", s))


def unwrap(s):
    """Drop parentheses that wrap the whole expression."""
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        for i, ch in enumerate(s):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(s) - 1:
                return s
        s = s[1:-1]
    return s


def short_def(s):
    if not s.startswith("CHECK") and not s.startswith("("):
        return s  # PRIMARY KEY, UNIQUE
    s = re.sub(CAST, "", s)
    s = re.sub(r"(?<!\w)\((\w+)\)", r"\1", s)
    s = re.sub(r"= ANY (?:\(\(ARRAY\[([^\]]*)\]\)\)|\(ARRAY\[([^\]]*)\]\))", lambda m: f"IN ({m[1] or m[2]})", s)
    return f"CHECK ({unwrap(s[6:].strip())})" if s.startswith("CHECK") else unwrap(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--migrations", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repo")
    ap.add_argument("--image")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.migrations, "*.up.sql")))
    if not files:
        print(f"schema_dump: no *.up.sql in {a.migrations}")
        return 2
    image = a.image or (compose_image(a.repo) if a.repo else "postgres:17-alpine")
    if sh("docker", "info").returncode != 0:
        print("schema_dump: docker is not reachable")
        return 2
    name = f"explain-neo-schema-{os.getpid()}"
    r = sh("docker", "run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD=pw", "-e", "POSTGRES_DB=app", image)
    try:
        if r.returncode != 0:
            print("schema_dump: docker run failed:", r.stderr.strip()[:400])
            return 2
        for _ in range(120):
            # TCP on purpose: the image's init-time server listens on the socket only, then restarts
            if sh("docker", "exec", name, "psql", "-h", "127.0.0.1", "-U", "postgres", "-d", "app", "-Atc",
                  "SELECT 1").returncode == 0:
                break
            time.sleep(1)
        else:
            print("schema_dump: postgres did not become ready")
            return 2
        # One session for all files, like golang-migrate: SET search_path in one file holds for the next.
        script = "".join(f"\\echo @@{os.path.basename(f)}\n{open(f, encoding='utf-8').read()}\n;\n" for f in files)
        r = sh("docker", "exec", "-i", name, "psql", "-U", "postgres", "-d", "app", "-v", "ON_ERROR_STOP=1", "-q",
               "-f", "-", input=script)
        if r.returncode != 0:
            at = re.findall(r"^@@(.+)$", r.stdout, re.M)
            print(f"schema_dump: {at[-1] if at else 'psql'} failed:\n{r.stderr.strip()[-800:]}")
            return 1

        def q(sql):
            r = sh("docker", "exec", "-i", name, "psql", "-U", "postgres", "-d", "app", "-At", "-v", "ON_ERROR_STOP=1",
                   "-c", " ".join(sql.split()))
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip())
            return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]

        cols, cons, idx, enums, trg, views = q(Q_COLS), q(Q_CONS), q(Q_IDX), q(Q_ENUM), q(Q_TRG), q(Q_VIEW)
    finally:
        sh("docker", "rm", "-f", "-v", name)

    many = len({c[0] for c in cols}) > 1
    tn = lambda s, t: f"{s}.{t}" if many else t
    tables, fks = {}, []
    for s, t, c, ty, nl, df in cols:
        tables.setdefault(tn(s, t), {"cols": [], "pk": [], "cons": [], "idx": [], "triggers": []})["cols"].append(
            [c, short_type(ty), nl, short_default(df)])
    for s, t, k, d, ccols, fs, ft, pcols, dl in cons:
        T = tables[tn(s, t)]
        if k == "p":
            T["pk"] = ccols
        if k == "f":
            for x, y in zip(ccols, pcols):
                fks.append([tn(s, t), x, tn(fs, ft), y, DEL.get(dl, "")])
        else:
            T["cons"].append(short_def(d))
    for s, t, d in idx:
        m = re.match(r"CREATE (UNIQUE )?INDEX (\S+) ON (?:ONLY )?\S+ USING (\w+) (\(.*?\))(?: WHERE (.*))?$", d)
        if not m:
            tables[tn(s, t)]["idx"].append(d)
            continue
        u, n, how, ic, where = m.groups()
        tables[tn(s, t)]["idx"].append(f"{u or ''}{n}{'' if how == 'btree' else ' USING ' + how} {ic}"
                                       + (f" WHERE {short_def(where)}" if where else ""))
    for s, t, d in trg:
        tables[tn(s, t)]["triggers"].append("TRIGGER " + re.sub(r"^CREATE TRIGGER ", "", d))
    out = {"meta": {"image": image, "migrations": len(files), "last": os.path.basename(files[-1]).split("_")[0],
                    "views": [v for _, v in views]},
           "tables": tables, "fks": fks, "enums": {n: v for n, v in enums}}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"schema: {len(tables)} table(s), {len(fks)} fk column(s), {len(views)} view(s), {len(files)} migration(s) on {image} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
