#!/usr/bin/env python3
"""Validate data.json (+ schema.json + snippets.txt) and render the explainer page.

Usage: build.py <data.json> [--schema schema.json] [--snippets snippets.txt] --out page.html

Prints `ERROR <where>: <msg>` / `WARN <where>: <msg>` lines, then `BUILT <file>` or `FAILED: N error(s)`.
Exit 0 built, 1 data errors (nothing written), 2 usage or unreadable input. Stdlib only.
"""
import argparse
import html
import json
import os
import re
import sys
from html.parser import HTMLParser

COLS = ("caller", "gateway", "service", "dep")
VOID = {"br", "hr", "img", "wbr"}
GENERIC = {
    "created_at": "เวลาสร้าง", "created_by": "ผู้สร้าง",
    "updated_at": "เวลาแก้ล่าสุด", "updated_by": "ผู้แก้ล่าสุด",
}
errors, warns = [], []


def err(where, msg):
    errors.append(f"ERROR {where}: {msg}")


def warn(where, msg):
    warns.append(f"WARN {where}: {msg}")


class Balance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.bad = [], None

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.bad = self.bad or f"unexpected </{tag}>"


def check_html(where, s):
    if not s:
        return
    p = Balance()
    p.feed(s)
    p.close()
    if p.bad:
        err(where, p.bad)
    elif p.stack:
        err(where, f"unclosed <{p.stack[-1]}>")


def need(where, obj, *keys):
    ok = True
    for k in keys:
        if obj.get(k) in (None, ""):
            err(where, f"missing '{k}'")
            ok = False
    return ok


def read_snippets(path):
    """`@@ id [path:start-end]` headers. A source makes the snippet a verbatim excerpt that explaincheck.py verifies."""
    out, src, cur = {}, {}, None
    for line in open(path, encoding="utf-8").read().split("\n"):
        m = re.match(r"^@@ (\S+)(?:\s+(\S+))?\s*$", line)
        if m:
            cur = m.group(1)
            if cur in out:
                err("snippets", f"duplicate id '{cur}'")
            out[cur] = []
            if m.group(2):
                src[cur] = m.group(2)
        elif cur is not None:
            out[cur].append(line)
        elif line.strip():
            err("snippets", f"text before the first '@@ id' header: {line.strip()[:40]}")
    return {k: "\n".join(v).strip("\n") for k, v in out.items()}, src


def check_arch(d):
    a = d["arch"]
    ids = set()
    for n in a.get("nodes", []):
        w = f"arch.nodes[{n.get('id')}]"
        if not need(w, n, "id", "col", "t"):
            continue
        if n["id"] in ids:
            err(w, "duplicate id")
        ids.add(n["id"])
        if n["col"] not in COLS:
            err(w, f"col must be one of {COLS}")
        if not n.get("b"):
            warn(w, "no body text")
        check_html(w, n.get("b"))
    cols = {n["id"]: COLS.index(n["col"]) for n in a.get("nodes", []) if n.get("col") in COLS and n.get("id")}
    if COLS.index("service") not in cols.values():
        err("arch", "needs at least one node with col 'service'")
    for e in a.get("edges", []):
        w = f"arch.edges[{e.get('from')}->{e.get('to')}]"
        if e.get("from") not in ids or e.get("to") not in ids:
            err(w, "unknown node")
        elif cols.get(e["from"], 0) >= cols.get(e["to"], 0):
            err(w, "edges go left to right (caller, gateway, service, dep)")
    for n in a.get("nodes", []):
        i = n.get("id")
        linked = any(i in (e.get("from"), e.get("to")) for e in a.get("edges", []))
        if i in ids and not linked and not n.get("dash"):
            err(f"arch.nodes[{i}]", "no edge touches this node")
    if a.get("default") and a["default"] not in ids:
        err("arch.default", "unknown node")
    check_html("arch.intro", a.get("intro"))


def merge_db(d, schema):
    db = d["db"]
    db.setdefault("tables", {})
    given = db["tables"]
    for t in sorted(set(schema["tables"]) - set(given)):
        err(f"db.tables[{t}]", "in schema.json but not described in data.json")
    for t in sorted(set(given) - set(schema["tables"])):
        err(f"db.tables[{t}]", "not in schema.json")
    merged = {}
    for t, s in schema["tables"].items():
        g = given.get(t, {})
        w = f"db.tables[{t}]"
        need(w, g, "d", "w")
        check_html(w, g.get("d"))
        check_html(w, g.get("w"))
        notes = g.get("notes", {})
        names = [c[0] for c in s["cols"]]
        for c in notes:
            if c not in names:
                err(w, f"notes for unknown column '{c}'")
        fk = {f[1]: f for f in schema["fks"] if f[0] == t}
        rows = []
        for name, ty, nullable, default in s["cols"]:
            note = notes.get(name) or GENERIC.get(name, "")
            if name in fk:
                f = fk[name]
                ref = f"→ {f[2]}.{f[3]}" + (f" · ON DELETE {f[4]}" if f[4] else "")
                note = ref + (" · " + note if note else "")
            elif not note and ty in schema.get("enums", {}):
                note = "enum: " + ", ".join(schema["enums"][ty])
            key = "PK" if name in s["pk"] else ("FK" if name in fk else "")
            rows.append([name, ty, nullable, default or "", note, key])
        merged[t] = {"d": g.get("d", ""), "w": g.get("w", ""), "cols": rows,
                     "cons": s["cons"] + s.get("triggers", []), "idx": s["idx"]}
    db["tables"] = merged
    db["fks"] = schema["fks"]
    db["meta"] = schema.get("meta", {})
    for v in db["meta"].get("views", []):
        if v not in (db.get("intro") or ""):
            warn("db.intro", f"view '{v}' is not mentioned")
    if db.get("layout"):
        flat = [t for c in db["layout"] for t in c]
        for t in sorted(set(merged) - set(flat)):
            err("db.layout", f"missing table '{t}'")
        for t in flat:
            if t not in merged:
                err("db.layout", f"unknown table '{t}'")
            if flat.count(t) > 1:
                err("db.layout", f"table '{t}' listed twice")
    if db.get("default") and db["default"] not in merged:
        err("db.default", "unknown table")
    check_html("db.intro", db.get("intro"))


def check_flows(d):
    F = d["flows"]
    lanes = F.get("lanes", {})
    ids, used = set(), set()
    for f in F.get("list", []):
        w = f"flows[{f.get('id')}]"
        need(w, f, "id", "t", "r", "uc", "lanes", "sum", "steps")
        if f.get("id") in ids:
            err(w, "duplicate id")
        ids.add(f.get("id"))
        for k in f.get("lanes", []):
            if k not in lanes:
                err(w, f"lane '{k}' not in flows.lanes")
        check_html(w + ".sum", f.get("sum"))
        check_html(w + ".note", f.get("note"))
        for x in f.get("warn", []):
            need(w + ".warn", x, "t", "b")
            check_html(w + ".warn", x.get("b"))
        for e in f.get("errs", []):
            if len(e) != 3:
                err(w, f"errs row needs [code, http, when]: {e}")
        for i, s in enumerate(f.get("steps", []), 1):
            sw = f"{w}.steps[{i}]"
            if s.get("div"):
                continue
            if not need(sw, s, "f", "t", "l", "h"):
                continue
            for k in (s["f"], s["t"]):
                if k not in f.get("lanes", []):
                    err(sw, f"lane '{k}' not in this flow's lanes")
            check_html(sw, s.get("b"))
            if not s.get("d") and not s.get("file"):
                err(sw, "no file reference (only return steps, d: true, may omit it)")
            if s.get("c"):
                used.add(s["c"])
                if s["c"] not in d["snippets"]:
                    err(sw, f"snippet '{s['c']}' not found")
    for s in sorted(set(d["snippets"]) - used):
        warn("snippets", f"'{s}' is not used by any step")
    if F.get("default") and F["default"] not in ids:
        err("flows.default", "unknown flow")
    linked = set()
    for G in d["caps"].get("groups", []):
        need("caps.groups", G, "g", "rows")
        for r in G.get("rows", []):
            w = f"caps[{r.get('name')}]"
            need(w, r, "name", "method", "path", "uc")
            for x in r.get("flows", []):
                fid = x[0] if isinstance(x, list) else x
                linked.add(fid)
                if fid not in ids:
                    err(w, f"unknown flow '{fid}'")
    for i in sorted(ids - linked - {None}):
        err(f"flows[{i}]", "not linked from any caps row")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--schema")
    ap.add_argument("--snippets")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        d = json.load(open(a.data, encoding="utf-8"))
        schema = json.load(open(a.schema, encoding="utf-8")) if a.schema else None
        d["snippets"], d["snippet_src"] = read_snippets(a.snippets) if a.snippets else ({}, {})
    except (OSError, ValueError) as e:
        print(f"build.py: {e}")
        return 2
    for k in ("service", "branch", "commit", "lead", "arch", "caps", "flows"):
        if not d.get(k):
            err(k, "missing")
    if errors:
        print("\n".join(errors))
        print(f"FAILED: {len(errors)} error(s)")
        return 1
    check_html("lead", d["lead"])
    for i, g in enumerate(d.get("glossary", [])):
        if len(g) != 2:
            err(f"glossary[{i}]", "needs [term, html]")
        else:
            check_html(f"glossary[{g[0]}]", g[1])
    if d.get("figs") and len(d["figs"]) > 4:
        err("figs", "at most 4")
    check_arch(d)
    if d.get("db"):
        if schema is None:
            err("db", "data.json has a db section but --schema was not given")
        else:
            merge_db(d, schema)
    elif schema and schema.get("tables"):
        err("db", "schema.json has tables but data.json has no db section")
    check_flows(d)
    for line in errors + warns:
        print(line)
    if errors:
        print(f"FAILED: {len(errors)} error(s), {len(warns)} warning(s)")
        return 1
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.html"), encoding="utf-8").read()
    blob = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\u0021--")
    title = html.escape(d.get("title") or d["service"] + " ทำงานอย่างไร")
    out = tpl.replace("{{TITLE}}", title).replace("/*DATA*/", blob)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(out)
    print(f"BUILT {a.out} ({len(out.encode('utf-8'))} bytes, {len(warns)} warning(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
