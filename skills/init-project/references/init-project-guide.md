# init-project: guide & maintainer reference

## What the template is

`assets/template/` is a **frozen, empty-but-runnable snapshot** of the `account-service`
hexagonal / DDD architecture. It is a real, compilable Go service under a **sentinel identity** so
it is CI-verifiable as-is:

| Sentinel | Replaced at generation with | Appears in |
|---|---|---|
| `example.com/neo/service` | `--module-path` | every `.go` import, `go.mod`, `.golangci.yaml`, `.mockery.yaml`, `repo-instance.md` |
| `neo-service` | `--service-name` | `docker-compose.yaml`, `.gitlab-ci.yml`, `README.md`, `bruno/`, `tests/e2e/`, `cmd/api/main.go`, `repo-instance.md` |
| `NEOSVC` | `--service-id` | `config/config.yaml` (`service_name`, `service_id`), `repo-instance.md` |
| `neoschema` | `--schema` (default: service name minus `-service`, dashes→underscores) | `config/config.yaml` (`schema`), `Makefile` (`PG_SCHEMA`), `docker-compose.yaml` (`postgres-init`), `tests/e2e/` |
| `NZQ` | `--error-prefix` (2-3 upper-case letters) | `internal/core/domain/errors.go`, `errorcatalog/{errors.json,embed_test.go}`, `README.md` (Appendix-E), `bruno/opencollection.yml`, `repo-instance.md`, code comments |

Generation (`scaffold.py`) is a **single-pass string substitution** of those five sentinels (never in
`go.sum`: a short sentinel can occur inside a base64 hash), then
`go mod tidy` + `git init` + `go build`. Generic steering placeholders (`{{MODULE_PATH}}`,
`<PREFIX>`, `<context>`, …) are **not** sentinels: they are left intact as placeholders for later
domain work.

## What's in the template (KEEP)

- **Layers**: `cmd/api` (gutted composition root, loads the error catalog first), `config` (loader +
  `logger/service/postgres/redis/kafka`), `internal/delivery/http/{router,middleware}` (the `/health`
  probe + middleware chain with `stdresp.ErrorHandler(catalog)`),
  `internal/adapters/repository/{postgres,redis,cache}` (low-level clients + `sqlc/db.go` +
  `transactor`/`utilities`/`dberror` + `migrations/000001_create_uuid_generate_v7`),
  `pkg/{clock,idgen,cache/valkey,lib/kafka}` (ambient (`idgen` = UUIDv7) + generic kafka).
- **Error codes**: `internal/core/domain/errors.go` (`<PREFIX>-8001` + `ErrorRefs()` +
  `NewDatabaseUnavailableError`, used by `dberror`) and `errorcatalog/` (embedded `errors.json` +
  tests). The only `internal/core/domain` content a fresh skeleton keeps.
  Error handling follows `.kiro/steering/errors.md`: domain
  constructors, usecase-owned mapping, port errors from gateways, and the three-field HTTP body.
- **Tooling**: `Makefile`, `Dockerfile`, `docker-compose.yaml` (postgres+valkey+kafka+mockoon
  placeholder), `.gitlab-ci.yml`
  (workflow auto-cancel + Go module cache; stages `prepare-mod` / `test` / `e2e-test` / `build` on
  `ec2-shell` for image push: no DinD *build*; `lint` runs in the `test` stage on merge requests),
  `scripts/lint.sh` (lint only the branch's new issues, for that job and the pre-push hook), `.golangci.yaml`,
  `.mockery.yaml`, `sqlc.yaml`, `.pre-commit-config.yaml`, `.gitignore`, the five pinned `tools/*` modules.
  `tests/e2e/` Jest + Playwright-request harness (`specs/health.e2e.ts` only) and
  `mockoon/placeholder.json` (empty env on `:8500`).
- **Agentic context**: `.kiro/steering/*` (generic guides + an empty-service `repo-instance.md`),
  `AGENTS.md` (commands + a pointer to `INDEX.md`, the only list of the guides) and a local `CLAUDE.md`
  link to it. **No** `.kiro/skills` or `.kiro/agents` in the template: those install from the neo plugin /
  `kiro.sh`, not per service.
  `bruno/` + `mockoon/` shells (READMEs + env; requests are authored per domain with the `bruno`
  skill, stubs regenerate per domain).
  - **One rule file.** `AGENTS.md` is the real file and `CLAUDE.md` is a relative symlink to it, so every
    agent reads the same text. The steering still wins over both. Keep `AGENTS.md` short: how to read the
    steering, the commands, and the rules that every session needs and no guide holds. Never repeat a
    guide in it.
  - **`CLAUDE.md` is gitignored by design** (`template/.gitignore`): this is a **Kiro-first** layout, and
    teammates who use Kiro don't carry a Claude file in the repo. Do not "fix" the gitignore rule and never
    `git add -f` the link. `AGENTS.md` is the file git carries, so it must never be ignored.
  - The template holds no `CLAUDE.md`: `scaffold.py` makes the link in the new project. A clone or a new
    worktree has no link, and that is right. `initcheck.py` fails on a copy, a wrong link, an ignored
    `AGENTS.md`, and a `CLAUDE.md` that git tracks or `.gitignore` does not name.
    `assets/test_rulefiles.py` tests this.

## What was removed (STRIP)

All business: `internal/core/usecase`, everything in `internal/core/domain` except `errors.go` (cut
to the dependency codes the skeleton raises) + `errorcatalog/` (cut to those rows),
`internal/adapters/{gateway,eventbus}`, business HTTP handlers/DTOs/routes, business sqlc
queries/migrations/seed (kept generic `sqlc/db.go` + the `uuid_generate_v7` migration), `internal/mocks`,
`pkg/{messaging,accountnumber,mocks}`, **business** e2e specs and mockoon upstream files (keep the
empty harness + `placeholder.json`), `docs/`, and the business `bruno` content.

## Boot model (why it runs with no Docker)

`cmd/api/app.go` dials Postgres **best-effort** first, then starts the HTTP server: on a missing or
unreachable DB it logs a warning (after at most 2s) and continues, so `go run ./cmd/api` serves
`/health` standalone. A failed HTTP **bind** logs `service.exited` and exits with code 1. When a real domain
is added later it tightens this as needed.

## Preconditions for generation

- **Go ≥ 1.26** on PATH.
- **Private module access** for the org `common-lib` the template imports
  (`gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2` **v2.3.0**): `GOPRIVATE` set for the
  host + git credentials. A warm module cache (having built `account-service` once) lets the build
  succeed offline. Without access, run `scaffold.py --no-build` and build later.

## Refreshing the snapshot (maintainer procedure)

When `account-service`'s conventions change, rebuild `assets/template/` in a scratch dir, then
`rsync` it back. Verify at every step: the frozen template MUST build and serve `/health` before it
is committed.

The template started from `account-service` and is now ahead of it: that repo has no `INDEX.md`, `errors.md`,
`AGENTS.md` or `scripts/`, and its other guides, linter config and middleware are older. **Keep the template's own
version** of `.kiro/steering/`, `internal/core/domain/`, `internal/delivery/http/`, `scripts/`, `bruno/`, `mockoon/`,
`tests/e2e/` and every file at its root except `go.mod` and `go.sum`, and carry a changed convention into them by
hand. Errors follow the template's `errors.md` (common-lib v2.3.0), never an older convention from the source. Keep
only the dependency codes the empty skeleton actually raises.

1. **Copy** a clean `account-service` into a scratch dir, excluding `.git/ vendor/ node_modules/
   __pycache__/ .DS_Store tests/e2e/{coverage,node_modules}/ *.out cover.profile` (keep `tools/`).
   Then copy the template's own files (listed above) over it.
2. **Rename to sentinels** across the tree: the real Go module path → `example.com/neo/service`, the
   service/container name → `neo-service`, the service id (`NEOACCT`-style) → `NEOSVC`, the postgres
   schema (`account`-style, in `config.yaml` / `Makefile` / compose `postgres-init`) → `neoschema`,
   the error prefix (`FRD`-style, in `errors.json` / `errors.go` / README Appendix-E) → `NZQ`.
   `go build` to prove the rename didn't break.
3. **Gut the composition root first** (`cmd/api/app.go` → best-effort boot, `http.go` →
   `buildHandlers()` returns `&router.Handlers{}`, delete `adapters.go`/`consumer.go`), then the
   **router** (`router.go` → `/health` + empty `Handlers struct{}`, delete business route files), then
   **config** (`config.go` → `logger/service/postgres/redis/kafka` only; `config.yaml` to match).
4. **Strip** the now-orphaned business packages (domains, usecases, gateways, eventbus adapters,
   business repos + migrations + queries + business sqlc, mocks, `pkg/messaging`, `pkg/accountnumber`,
   business e2e specs and mockoon upstream files (keep `tests/e2e` harness + `health.e2e.ts` +
   `mockoon/placeholder.json`), `docs/`, business `bruno`). Keep `internal/core/domain/errors.go` +
   `errorcatalog/` cut to the codes the skeleton raises (`<PREFIX>-8001`), and keep migration
   `000001_create_uuid_generate_v7` (renumber it to `000001` if the source numbers it later).
5. **Genericize** the docs/config that name the business: `README.md`, `AGENTS.md`,
   `repo-instance.md` (empty-service version), `docker-compose.yaml`, `Makefile`, `.gitlab-ci.yml`,
   `mockoon/README.md`, `bruno/{README.md,opencollection.yml,environments/*}`.
6. **Verify**: `gofmt -l` clean, `go build ./...` + `go vet ./...` = 0, `go test -short ./...` green,
   and `go run ./cmd/api` + `curl /health` = `{"status":"ok"}` with **no Docker** and **no panic**.
   Grep that no `internal/core/usecase` or `internal/core/domain/<sub>` import survives in
   `adapters`/`delivery`/`pkg` (the domain root, for error constructors, is allowed), and that
   no business term remains in service files. Do **not** reintroduce `.kiro/skills` or `.kiro/agents`
   into the freeze (plugin-owned, not project-owned).
7. **Freeze**: `rsync -a` the verified scratch tree into `assets/template/` (same excludes, and without
   the local `CLAUDE.md` link) and re-run the build + `/health` check **inside** the frozen location to prove
   the copy dropped nothing.
