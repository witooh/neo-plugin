#!/usr/bin/env python3
"""L1 tripwire for a built explainer page: every reference must exist and every section must render.

Usage: explaincheck.py <page.html> --repo <service-repo> [--workspace <folder of sibling repos>]

Prints ERROR / WARN / NOTE lines, then `PASS: 0 error(s)` or `FAIL: N error(s)`.
Exit 0 pass, 1 errors, 2 could not check. Needs node for the render check.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

REF = re.compile(r"^(?P<path>[^\s:()]+)(?::(?P<a>\d+)(?:[-–](?P<b>\d+))?)?(?:\s+\((?P<sym>[^)]+)\))?$")
INLINE = re.compile(r"<code>([\w.-]+/[\w./-]+\.(?:go|sql|ya?ml|md|json|ts|avsc|proto)(:[\d–-]+)?)</code>")
ROUTE = re.compile(r'\.(?:GET|POST|PUT|PATCH|DELETE)\(\s*"(?!/?(?:health|livez|readyz|metrics|swagger))')
SKIP = {"vendor", ".git", ".claude", "node_modules", "mocks", "tests", "testdata"}
KAFKA = re.compile(r"kafka|franz-go|sarama", re.I)
errors, notes = [], []


class Tree:
    def __init__(self, repo, workspace):
        self.repo, self.ws = repo, workspace

    def find(self, path):
        """Repo-relative first, then `<sibling-repo>/...` in the workspace."""
        for root in (self.repo, self.ws):
            p = os.path.normpath(os.path.join(root, path))
            if os.path.exists(p):
                return p
        return None


def check_ref(tree, where, ref):
    m = REF.match(ref.strip())
    if not m:
        errors.append(f"{where}: cannot parse reference '{ref}' (use path, path:line, path:a-b, optional (Symbol))")
        return
    p = tree.find(m["path"])
    if not p:
        errors.append(f"{where}: no such path '{m['path']}'")
        return
    if os.path.isdir(p):
        if m["a"] or m["sym"]:
            errors.append(f"{where}: '{m['path']}' is a directory")
        return
    text = open(p, encoding="utf-8", errors="replace").read()
    if m["a"]:
        a, b, n = int(m["a"]), int(m["b"] or m["a"]), text.count("\n") + 1
        if not 1 <= a <= b <= n:
            errors.append(f"{where}: '{ref}' is outside the file ({n} lines)")
    if m["sym"] and m["sym"] not in text:
        errors.append(f"{where}: '{m['sym']}' does not appear in {m['path']}")


def check_excerpt(tree, sid, text, src):
    where = f"snippet {sid}"
    before = len(errors)
    check_ref(tree, where, src)
    m = REF.match(src)
    if len(errors) > before or not m["a"]:
        if m and not m["a"]:
            errors.append(f"{where}: a source needs a line range, got '{src}'")
        return
    lines = open(tree.find(m["path"]), encoding="utf-8", errors="replace").read().split("\n")
    body = [x.strip() for x in lines[int(m["a"]) - 1:int(m["b"] or m["a"])]]
    i = 0
    for ln in (x.strip() for x in text.split("\n")):
        if not ln or re.fullmatch(r"(//|--|#)?\s*(…|\.\.\.)", ln):
            continue
        try:
            i = body.index(ln, i) + 1
        except ValueError:
            errors.append(f"{where}: line is not in {src} (in order): {ln[:80]}")
            return


def check_inline(tree, where, node):
    """File paths cited in prose: an error when they carry a line, a note otherwise (it may be an S3 key)."""
    if isinstance(node, dict):
        for k, v in node.items():
            check_inline(tree, f"{where}.{node.get('id') or k}" if k in ("b", "sum", "warn", "d", "w") else where, v)
    elif isinstance(node, list):
        for v in node:
            check_inline(tree, where, v)
    elif isinstance(node, str):
        for ref, line in INLINE.findall(node):
            if line:
                check_ref(tree, where, ref)
            elif not tree.find(ref):
                notes.append(f"{where}: no such path '{ref}' in prose")


def go_inventory(repo):
    routes, bins, kafka = 0, set(), False
    for dp, dns, fns in os.walk(repo):
        dns[:] = [d for d in dns if d not in SKIP and "worktree" not in d]
        for f in fns:
            if f == "go.mod" and dp == repo:
                kafka = bool(KAFKA.search(open(os.path.join(dp, f), encoding="utf-8").read()))
            if not f.endswith(".go") or f.endswith("_test.go"):
                continue
            t = open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
            routes += len(ROUTE.findall(t))
            if f == "main.go" and re.search(r"^package main\b", t, re.M):
                rel = os.path.relpath(dp, repo)
                if not rel.startswith("tools"):
                    bins.add(rel)
    return routes, sorted(bins), kafka


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--workspace")
    a = ap.parse_args()
    repo = os.path.abspath(a.repo)
    tree = Tree(repo, os.path.abspath(a.workspace) if a.workspace else os.path.dirname(repo))
    try:
        page = open(a.page, encoding="utf-8").read()
        d = json.loads(re.search(r'id="explain-data">(.*?)</script>', page, re.S).group(1))
    except (OSError, AttributeError, ValueError) as e:
        print(f"explaincheck: cannot read {a.page}: {e}")
        return 2
    if not os.path.isdir(repo) or not shutil.which("node"):
        print("explaincheck: needs an existing --repo and node on PATH")
        return 2

    refs = 0
    for n in d["arch"]["nodes"]:
        for r in n.get("f") or []:
            check_ref(tree, f"arch {n['id']}", r)
            refs += 1
    for f in d["flows"]["list"]:
        for i, s in enumerate(f["steps"], 1):
            fs = s.get("file") or []
            for r in [fs] if isinstance(fs, str) else fs:
                check_ref(tree, f"flow {f['id']} step {i}", r)
                refs += 1
    for part in ("lead", "arch", "db", "caps", "flows", "glossary"):
        check_inline(tree, part, d.get(part))
    for sid, src in d.get("snippet_src", {}).items():
        check_excerpt(tree, sid, d["snippets"][sid], src)

    r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "smoke.js"), a.page],
                       text=True, capture_output=True)
    smoke = [x for x in r.stdout.splitlines() if x]
    if r.returncode not in (0, 1) or (r.returncode == 1 and not any(x.startswith("ERROR") for x in smoke)):
        smoke.append("ERROR smoke: " + (r.stderr.strip().splitlines() or ["crashed"])[-1])

    routes, bins, kafka = go_inventory(repo)
    http = {(x["method"], x["path"]) for g in d["caps"]["groups"] for x in g["rows"]
            if x["method"] in ("GET", "POST", "PUT", "PATCH", "DELETE")}
    if routes != len(http):
        notes.append(f"routes: {routes} registration(s) in Go without health checks, {len(http)} distinct in caps")
    boxes = sum(n["col"] == "service" for n in d["arch"]["nodes"])
    if len(bins) != boxes:
        notes.append(f"binaries: {', '.join(bins) or 'none'} vs {boxes} service node(s)")
    has = any("kafka" in json.dumps(n, ensure_ascii=False).lower() for n in d["arch"]["nodes"])
    if kafka and not has:
        notes.append("go.mod has a Kafka library but no arch node mentions Kafka")

    for e in errors:
        print("ERROR ref " + e)
    for x in smoke:
        print(x)
    for n in notes:
        print(f"NOTE {n} — needs fresh-eyes")
    n = len(errors) + sum(x.startswith("ERROR") for x in smoke)
    print(f"{'FAIL' if n else 'PASS'}: {n} error(s), {refs} reference(s), {len(d.get('snippet_src', {}))} verified excerpt(s)")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
