#!/usr/bin/env python3
"""L1 deterministic verify for an init-project scaffold.

Run against a freshly generated service. Proves it builds + vets, carries the
right identity (incl. the error code prefix), has zero business survivors, keeps the
steering placeholders, and serves /health via a best-effort (never-panicking) boot path.

Usage:
    initcheck.py --target-dir DIR --module-path PATH --service-name NAME --service-id ID
                 --error-prefix PFX [--schema SCHEMA]
Exit code 0 = all checks pass, 1 = a check failed, 2 = bad invocation.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SENTINELS = {"module": "example.com/neo/service", "name": "neo-service", "id": "NEOSVC", "schema": "neoschema",
             "prefix": "NZQ"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", "vendor"}
SKIP_FILES = {"go.sum"}  # base64 hashes: a short sentinel can occur inside one by chance

MANIFEST = [
    "cmd/api/main.go", "cmd/api/app.go", "cmd/api/http.go",
    "config/config.go", "config/config.yaml",
    "internal/delivery/http/router/router.go",
    "internal/delivery/http/middleware/middleware.go",
    "internal/core/domain/errors.go",
    "internal/core/domain/errorcatalog/embed.go", "internal/core/domain/errorcatalog/errors.json",
    "internal/adapters/repository/postgres/migrations/000001_create_uuid_generate_v7.up.sql",
    "internal/adapters/repository/postgres/migrations/000001_create_uuid_generate_v7.down.sql",
    "go.mod", "go.sum", "Dockerfile", "Makefile", "docker-compose.yaml",
    "scripts/check-coverage.sh", "scripts/lint.sh",
    "tests/e2e/package.json", "tests/e2e/package-lock.json", "tests/e2e/jest.config.ts",
    "tests/e2e/specs/health.e2e.ts", "mockoon/placeholder.json",
    ".kiro/steering/INDEX.md", ".kiro/steering/structure.md", ".kiro/steering/errors.md",
    ".kiro/steering/repo-instance.md",
    "tools/sqlc/go.mod", "tools/mockery/go.mod", "tools/golang-migrate/go.mod",
    "tools/golangci-lint/go.mod", "tools/govulncheck/go.mod",
]

# internal/core/domain holds only the error codes + catalog until the first domain lands.
DOMAIN_ALLOWED = {"errors.go", "errorcatalog"}

BUSINESS_ABSENT = [
    "internal/core/usecase",
    "internal/adapters/gateway", "internal/adapters/eventbus",
    "internal/mocks", "pkg/messaging", "pkg/accountnumber",
]

RESULTS: list[tuple[bool, str, str]] = []


def check(ok: object, label: str, detail: str = "") -> None:
    RESULTS.append((bool(ok), label, detail))


def walk_texts(root: Path):
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name in SKIP_FILES:
                continue
            path = Path(dirpath) / name
            try:
                yield path, path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue


def rule_file_problems(root: Path) -> tuple[list[str], list[str]]:
    """(problems, notes) about the rule files of root. Right is: AGENTS.md is a real file that git carries, and
    CLAUDE.md is a symlink to it that stays on this machine, because .gitignore names it. A new clone or worktree
    has no CLAUDE.md, so its absence is right too. A CLAUDE.md that git tracks is a note: a person decides.
    migrate-project's structurecheck.py uses this check too."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True).stdout.strip()

    def ignored_by(name: str) -> str:
        rule = re.match(r"(.*?):(\d+):(.*)\t", git("check-ignore", "-v", "--", name))
        return f"{rule[1]}:{rule[2]}" if rule and not rule[3].startswith("!") else ""

    agents, claude = root / "AGENTS.md", root / "CLAUDE.md"
    in_git, tracked = bool(git("rev-parse", "--git-dir")), bool(git("ls-files", "--", claude.name))
    problems, notes = [], []
    if agents.is_symlink():
        problems.append("AGENTS.md is a symlink: it must be the real file")
    elif not agents.is_file():
        problems.append("AGENTS.md is missing")
    if rule := ignored_by(agents.name):
        problems.append(f"git ignores AGENTS.md ({rule}): it must be committed")
    if claude.is_symlink():
        to = os.readlink(claude)
        if os.path.normpath(to) != agents.name:
            problems.append(f"CLAUDE.md links to {to}: it must link to AGENTS.md in the same folder")
    elif claude.exists() and not tracked:
        problems.append("CLAUDE.md is a file of its own: it must be a symlink to AGENTS.md")
    if tracked:
        notes.append("git tracks CLAUDE.md: the blueprint keeps it out of git, so ask the user whether it leaves")
    elif in_git and not re.match(r"\.gitignore:", ignored_by(claude.name)):
        problems.append(".gitignore does not ignore CLAUDE.md: the link stays on each machine, so add the line")
    return problems, notes


def probe_health(t: Path) -> tuple[bool, str]:
    """Build cmd/api, boot it on an ephemeral port with no infrastructure, and
    confirm GET /health returns 200 with no panic: the runnable promise asserted
    behaviorally (best-effort boot), not by grepping the source for "panic"."""
    workdir = Path(tempfile.mkdtemp(prefix="initcheck-"))
    try:
        binpath = workdir / "svc"
        if subprocess.run(["go", "build", "-o", str(binpath), "./cmd/api"],
                          cwd=t, capture_output=True, text=True).returncode != 0:
            return False, "cmd/api failed to build"
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        logf = (workdir / "boot.log").open("w+")
        proc = subprocess.Popen([str(binpath)], cwd=t, stdout=logf, stderr=subprocess.STDOUT,
                                env={**os.environ, "SERVICE_PORT": str(port)})
        try:
            url = f"http://127.0.0.1:{port}/health"
            served = False
            for _ in range(40):
                if proc.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(url, timeout=1) as resp:
                        if resp.status == 200 and b"ok" in resp.read():
                            served = True
                            break
                except (urllib.error.URLError, OSError):
                    pass
                time.sleep(0.25)
            logf.seek(0)
            if "PANIC" in logf.read():
                return False, "boot log contains PANIC"
            if not served:
                return False, f"/health did not return 200 on :{port} (boot may have failed)"
            return True, f"served /health on :{port}, no panic"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            logf.close()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-dir", required=True)
    ap.add_argument("--module-path", required=True)
    ap.add_argument("--service-name", required=True)
    ap.add_argument("--service-id", required=True)
    ap.add_argument("--error-prefix", required=True)
    ap.add_argument("--schema", default=None,
                    help="postgres schema passed to scaffold.py (default: derived from --service-name)")
    args = ap.parse_args()
    if args.schema is None:
        args.schema = re.sub(r"-service$", "", args.service_name).replace("-", "_")

    t = Path(args.target_dir).expanduser().resolve()
    if not t.is_dir():
        print(f"error: target {t} not found", file=sys.stderr)
        sys.exit(2)
    texts = list(walk_texts(t))

    b = subprocess.run(["go", "build", "./..."], cwd=t, capture_output=True, text=True)
    check(b.returncode == 0, "go build ./...", b.stderr.strip()[:400])
    v = subprocess.run(["go", "vet", "./..."], cwd=t, capture_output=True, text=True)
    check(v.returncode == 0, "go vet ./...", v.stderr.strip()[:400])

    m = subprocess.run(["go", "list", "-m"], cwd=t, capture_output=True, text=True)
    check(m.stdout.strip() == args.module_path, "module identity", f"go list -m = {m.stdout.strip()!r}")

    mv = subprocess.run(["go", "mod", "verify"], cwd=t, capture_output=True, text=True)
    check(mv.returncode == 0, "go mod verify", (mv.stdout + mv.stderr).strip()[:200])

    user = {"module": args.module_path, "name": args.service_name, "id": args.service_id, "schema": args.schema,
            "prefix": args.error_prefix}
    leftover = []
    for key, sent in SENTINELS.items():
        if user[key] == sent:
            continue  # the user chose the sentinel value itself: not a leftover
        hits = [str(p.relative_to(t)) for p, txt in texts if sent in txt]
        if hits:
            leftover.append(f"{sent} in {hits[:3]}")
    check(not leftover, "no leftover sentinels", "; ".join(leftover))

    struct = t / ".kiro/steering/structure.md"
    check(struct.is_file() and "{{MODULE_PATH}}" in struct.read_text(encoding="utf-8"),
          "steering placeholders preserved", "expected {{MODULE_PATH}} in structure.md")

    missing = [f for f in MANIFEST if not (t / f).exists()]
    check(not missing, "manifest present", f"missing: {missing}")

    findings = sum(rule_file_problems(t), [])
    check(not findings, "AGENTS.md is the one rule file", "; ".join(findings))

    present = [d for d in BUSINESS_ABSENT if (t / d).exists()]
    domain_dir = t / "internal/core/domain"
    if domain_dir.is_dir():
        present += [f"internal/core/domain/{p.name}" for p in domain_dir.iterdir()
                    if p.name not in DOMAIN_ALLOWED]
    check(not present, "zero business survivors", f"present: {present}")

    # Outer layers may import the domain root (error constructors), nothing deeper and no usecase.
    outer = {("internal", "adapters"), ("internal", "delivery")}
    import_domain = re.compile(r'"[^"]*/internal/core/(?:usecase|domain/)')
    dom = []
    for p, txt in texts:
        if p.suffix != ".go":
            continue
        parts = p.relative_to(t).parts
        if (parts[:2] in outer or parts[:1] == ("pkg",)) and import_domain.search(txt):
            dom.append(str(p.relative_to(t)))
    check(not dom, "outer layers import only the domain root", f"{dom[:3]}")

    router = t / "internal/delivery/http/router/router.go"
    rtext = router.read_text(encoding="utf-8") if router.is_file() else ""
    check('r.GET("/health"' in rtext and re.search(r"type Handlers struct\s*{\s*}", rtext) is not None,
          "/health route wired + empty Handlers", "")

    gomod = t / "go.mod"
    gtext = gomod.read_text(encoding="utf-8") if gomod.is_file() else ""
    check("gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2 v2.3.0" in gtext,
          "common-lib v2.3.0", "")

    mw = t / "internal/delivery/http/middleware/middleware.go"
    mwtext = mw.read_text(encoding="utf-8") if mw.is_file() else ""
    old_mw = [s for s in ("ServiceIdMiddleware", "ErrorLoggingMiddleware", "GetServiceId", "GinErrorHandler")
              if s in mwtext]
    has_new = all(s in mwtext for s in (
        "CorrelationIdMiddleware", "RequestIdMiddleware", "LoggingMiddleware",
        "stdresp.ErrorHandler(catalog)", "Recovery",
    ))
    check(not old_mw and has_new, "common-lib v2.3.0 middleware chain",
          (f"removed symbols: {old_mw}; " if old_mw else "") +
          ("" if has_new else "missing RequestIdMiddleware/LoggingMiddleware/ErrorHandler(catalog)"))

    cat = t / "internal/core/domain/errorcatalog/errors.json"
    try:
        catalog = json.loads(cat.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        catalog = {}
    codes = [e.get("code", "") for e in catalog.get("errors", [])]
    check(catalog.get("prefix") == args.error_prefix
          and all(c.startswith(args.error_prefix + "-") for c in codes),
          "error catalog prefix", f"prefix={catalog.get('prefix')!r} codes={codes}")

    idgen = t / "pkg/idgen/idgen.go"
    mig = t / "internal/adapters/repository/postgres/migrations/000001_create_uuid_generate_v7.up.sql"
    # Match the NewString body, not a comment that merely names NewV7.
    check(idgen.is_file()
          and re.search(r"NewString\(\) string \{[^}]*uuid\.NewV7\(\)", idgen.read_text(encoding="utf-8"))
          and mig.is_file() and "uuid_generate_v7()" in mig.read_text(encoding="utf-8"),
          "UUIDv7 default (idgen + uuid_generate_v7 migration)", "")

    cfg_yaml = t / "config/config.yaml"
    ytext = cfg_yaml.read_text(encoding="utf-8") if cfg_yaml.is_file() else ""
    check(f"service_name: {args.service_id}" in ytext,
          "logger.service_name matches service id", "")

    # Standard images (tooling.md: Standard images).
    compose = t / "docker-compose.yaml"
    ctext = compose.read_text(encoding="utf-8") if compose.is_file() else ""
    required_images = (
        "valkey/valkey-bundle:8-alpine",
        "postgres:17-alpine",
        "apache/kafka:4.1.0",
        "mockoon/cli:9.7.0",
    )
    missing_img = [img for img in required_images if img not in ctext]
    banned = []
    for bad, why in (
        ("apache/kafka:3.7.0", "kafka must be 4.1.0"),
        ("valkey/valkey:8-alpine", "use valkey-bundle, not plain valkey"),
        ("public.ecr.aws/docker/library/postgres", "use Hub postgres:17-alpine"),
        ("public.ecr.aws/docker/library/redis", "use valkey-bundle, not ECR redis"),
    ):
        if bad in ctext:
            banned.append(why)
    check(not missing_img and not banned, "compose standard images",
          (f"missing {missing_img}; " if missing_img else "") + ("; ".join(banned) if banned else ""))

    df = t / "Dockerfile"
    dtext = df.read_text(encoding="utf-8") if df.is_file() else ""
    df_ok = (
        "public.ecr.aws/docker/library/golang:1.26-alpine" in dtext
        and "public.ecr.aws/docker/library/alpine:3.21" in dtext
        and "alpine:latest" not in dtext
    )
    check(df_ok, "Dockerfile standard images",
          "" if df_ok else "need golang:1.26-alpine builder + alpine:3.21 final, no alpine:latest")

    ci = t / ".gitlab-ci.yml"
    citext = ci.read_text(encoding="utf-8") if ci.is_file() else ""
    check("public.ecr.aws/docker/library/golang:1.26" in citext,
          "CI golang image", "need public.ecr.aws/docker/library/golang:1.26")
    top = re.search(r"(?m)^variables:\n((?:[ \t].*\n)*)", citext)
    top_vars = top.group(1) if top else ""
    check("tcp://docker:2375" not in top_vars and "DOCKER_TLS_CERTDIR" not in top_vars,
          "CI top-level variables have no leftover DinD",
          "DinD host/TLS belong on the e2e-test job only")
    check("e2e-test:" in citext, "CI e2e-test job", "")
    hook = t / ".pre-commit-config.yaml"
    hooktext = hook.read_text(encoding="utf-8") if hook.is_file() else ""
    check(re.search(r"(?m)^lint:$", citext) and "scripts/lint.sh" in citext
          and "scripts/lint.sh" in hooktext and os.access(t / "scripts/lint.sh", os.X_OK),
          "lint gate in CI and pre-push", "both must run an executable scripts/lint.sh")
    check("public.ecr.aws/docker/library/node:22-alpine" in citext,
          "CI e2e node image", "need public.ecr.aws/docker/library/node:22-alpine")
    check("public.ecr.aws/docker/library/docker:28.5.1" in citext,
          "CI e2e docker image", "need public.ecr.aws/docker/library/docker:28.5.1")
    if re.search(r"docker:[^\s]*dind", citext):
        check("public.ecr.aws/docker/library/docker:28.5.1-dind" in citext,
              "CI dind pin", "need public.ecr.aws/docker/library/docker:28.5.1-dind")
    check("placeholder.json" in ctext, "compose mockoon placeholder", "")

    ok, detail = probe_health(t)
    check(ok, "boots + serves /health without infra (no panic)", detail)

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    for ok, label, detail in RESULTS:
        line = f"  [{'PASS' if ok else 'FAIL'}] {label}"
        if detail and not ok:
            line += f" : {detail}"
        print(line)
    print(f"\ninitcheck: {passed}/{len(RESULTS)} checks passed")
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
