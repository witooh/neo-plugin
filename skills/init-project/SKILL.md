---
name: init-project
description: >
  Scaffold a brand-new Go hexagonal / DDD microservice from a bundled, frozen template, an
  empty-but-runnable account-service snapshot (clean layers, tooling, infra, `.kiro/` steering)
  with ZERO business domains. It builds and serves `GET /health` immediately, ready to
  extend with the first domain later. Asks the service identity (Go
  module path, name, id, postgres schema, error code prefix, target dir), runs `scaffold.py` (copy +
  sentinel-substitute + go mod tidy + git init + build), then verifies (L1 `initcheck.py` + L2
  fresh-eyes). Trigger on:
  "init project", "/init-project", "scaffold a service", "new service from template",
  "bootstrap a Go service", "สร้าง project ใหม่", "สร้าง service ใหม่", "scaffold service ใหม่",
  "โครง service เปล่า", "ตั้งโปรเจกต์ใหม่ตาม account-service", "ทำ boilerplate", "new Go service
  skeleton". Needs Go >= 1.26 and GOPRIVATE access to the org `common-lib` the template needs.
  NOTE: only CREATES the empty skeleton: adding domains / AC / endpoints is later work,
  not this skill.
---

# init-project

Scaffold a **new Go hexagonal / DDD microservice** from a bundled, frozen template, an
empty-but-runnable snapshot of the `account-service` architecture (clean layers + tooling + infra
wiring + `.kiro/` steering + `AGENTS.md`) with **zero business domains**. The generated project
builds and serves `GET /health` immediately and is ready to extend with the first domain later
with no setup.

> This skill **only creates the empty skeleton**. Adding domains / AC / endpoints / tests is later
> work, not this skill.

## What it produces

A complete service skeleton under the target dir:

- **Layers**: `cmd/api` (composition root), `config`, `internal/delivery/http/{router,middleware}`
  (with `/health`), `internal/adapters/repository/{postgres,redis,cache}`,
  `pkg/{clock,idgen,cache/valkey,lib/kafka}`.
- **Error codes** (common-lib v2.3.0): `internal/core/domain/errors.go` + `errorcatalog/` (embedded
  `errors.json` with the service prefix, loaded + checked at startup; only `<PREFIX>-8001` database
  unavailable so far). Every error passed to `c.Error` renders `{ responseCode, errorCode, errorMessage }` via
  `stdresp.ErrorHandler(catalog)`. `.kiro/steering/errors.md` is the single error contract
  (domain constructors + `ErrorRefs()`, usecase mapping, gateway port errors).
- **UUIDv7 by default**: `pkg/idgen` `System()` yields UUIDv7; migration
  `000001_create_uuid_generate_v7` adds `uuid_generate_v7()` for DB-generated ids (PostgreSQL 17 has no
  `uuidv7()`).
- **Tooling**: `Makefile`, `Dockerfile`, `docker-compose.yaml` (postgres + valkey + kafka + mockoon
  placeholder), `.gitlab-ci.yml` (workflow + Go cache; `prepare-mod` / `test` / `lint` /
  `e2e-test` / `ec2-shell` `build`), `.golangci.yaml`, `.mockery.yaml`, `sqlc.yaml`, pinned `tools/*` modules.
  `tests/e2e` is the Jest + Playwright-request harness with a `GET /health` spec; `mockoon/`
  ships an empty `placeholder.json` so the stub container starts before any upstream exists.
- **Agentic context**: `.kiro/steering/*` (architecture guides) + `AGENTS.md`, the one rule file for every
  agent. Commit it. `CLAUDE.md` is a symlink to it that stays on this machine: git ignores it on purpose.
  Skills come from the plugin / user install: **not** bundled under the service tree.
- `internal/core/usecase`, the rest of `internal/core/domain` (beyond `errors.go` + `errorcatalog/`),
  gateways, and HTTP handlers are **added later as domains**, not the skeleton: a fresh service
  legitimately has none.

The boot path is **best-effort**: `go run ./cmd/api` serves `/health` even with no Postgres / Redis /
Kafka running (it warns and continues: it never panics on missing infra).

## Tools

| Tool | Purpose |
|---|---|
| `AskUserQuestion` / chat | Gather the new service's identity (module path, name, id, postgres schema, error prefix, target dir). |
| `Bash` | Run `assets/scaffold.py` (generate) + `assets/initcheck.py` (L1 verify). |
| Sub-agent | Dispatch the L2 independent verifier (`references/init-verifier.md`). |
| `Read` | Read the guide / verifier references. |

In the steps below, `<skill-dir>` is this skill's base directory (shown to you when the skill loads).

## Preconditions

- **Go ≥ 1.26** on PATH.
- **Private module access** for the org `common-lib` the template depends on, `GOPRIVATE` set for
  the module host (e.g. `gitlab.awesome-poc-th.com/*`) **and** working git credentials (SSH or
  `~/.netrc`). Without it `go mod tidy` / `go build` fail with an auth error and `scaffold.py` prints
  a hint; you can still create the project with `--no-build` and tell the user to build once they
  have access.

## Steps

1. **Gather identity.** Get six values from the user (ask for the module path first; derive
   sensible suggestions for the rest and confirm):
   - **module path**: the Go module path, e.g. `gitlab.awesome-poc-th.com/libero-engineering/core/<svc>`.
   - **service name**: kebab-case; default to the **last path segment** of the module.
   - **service id**: UPPER short id used as `logger.service_name` and the success envelope
     `serviceId` (e.g. `NEOPAY`); suggest one from the name and confirm.
   - **postgres schema**: the schema this service owns inside the shared database (services share
     one database: `sit_core`: one schema per service, pinned via `search_path`); suggest the
     service name minus a trailing `-service` with dashes→underscores (e.g. `account-service` →
     `account`) and confirm.
   - **error prefix**: 2-3 upper-case letters every error code carries (`<PREFIX>-NNNN`, e.g.
     fraud-service → `FRD`); suggest one from the name and confirm (the org may already have
     assigned one).
   - **target dir**: where to create the project (suggest a sibling dir `../<service-name>`).

   Confirm all six before generating. Never invent the module path: it is org-specific; ask.

2. **Generate.** Run the bundled scaffold:
   ```bash
   python3 <skill-dir>/assets/scaffold.py \
     --target-dir <dir> --module-path <mod> --service-name <name> --service-id <id> --schema <schema> \
     --error-prefix <PFX>
   ```
   It copies the frozen template, substitutes the five sentinels, runs `go mod tidy`, `git init`, and
   `go build ./...`. If the build fails on private-module auth (the output may print a hint), the
   project is already complete. Do not run `scaffold.py` again: it refuses a folder that has a `.git/`. Tell the
   user to run `go mod tidy && go build ./...` once they have access.

3. **L1 verify (deterministic).** Run the checker; **every check must PASS**:
   ```bash
   python3 <skill-dir>/assets/initcheck.py \
     --target-dir <dir> --module-path <mod> --service-name <name> --service-id <id> --schema <schema> \
     --error-prefix <PFX>
   ```
   It proves: build + vet, module identity, `go mod verify`, no leftover sentinels, steering
   placeholders preserved, manifest present, zero business survivors, outer layers import only the
   domain root, `/health` wired with an empty `Handlers`, `AGENTS.md` the one rule file, the
   v2.3.0 chain + catalog prefix, UUIDv7 defaults, and a best-effort (never-panicking) boot path. If
   any check FAILs, fix and re-run before reporting success.

4. **L2 verify (independent).** Spawn a read-only sub-agent (no write, edit, or commit) with the
   contract in `references/init-verifier.md`, passing all six values of step 1. It independently
   confirms the project is a genuinely empty, runnable skeleton (serves `/health` without Docker, no
   business leak, steering intact). Relay any issue it surfaces.


5. **Report.** Summarize concisely: where the project is, that it builds + serves `/health`, and the
   next step: `cd <dir> && go run ./cmd/api` (curl `localhost:8080/health`). Adding the first domain
   is later work, not this skill.

## Notes

- The bundled template is a **frozen snapshot** under `assets/template/` (sentinel module path
  `example.com/neo/service`, name `neo-service`, id `NEOSVC`, postgres schema `neoschema`, error
  prefix `NZQ`; `go.sum` is never substituted). To
  refresh it when `account-service`'s conventions change, follow `references/init-project-guide.md`.
- Generic steering placeholders (`{{MODULE_PATH}}`, `<context>`, …) are intentionally left unresolved
  as placeholders for later domain work: only the five sentinels are substituted at generation time.
