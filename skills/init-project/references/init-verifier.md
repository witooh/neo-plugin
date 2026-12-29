# init-project: L2 fresh-eyes verifier

You are an **independent reviewer**. A freshly scaffolded Go service has been generated at the path
you were given. It claims to be an **empty-but-runnable hexagonal/DDD skeleton**: clean layers +
tooling + infra wiring + `.kiro/` steering, with **zero business domains**, that serves `GET /health`
with no setup. Your job is to confirm that claim by reading the project (and, if you can, running it).
You did **not** generate it: trust nothing until you have checked it.

You are given: the **target dir** and the intended **module path / service name / service id /
postgres schema / error prefix**.

## Check each of these and report PASS/FAIL with evidence

1. **Runs without Docker, never panics on infra.** Read `cmd/api/app.go` + `cmd/api/http.go` +
   `cmd/api/main.go`. Confirm `Run()` starts the HTTP server and dials Postgres **best-effort**: a
   missing/unreachable DB must `logger.Warn` and continue, **not** `logger.Panic`. (A failed HTTP
   *bind* logs `service.exited` and exits 1.) If `go` is available, actually run it: `cd <dir> && go build -o /tmp/v ./cmd/api
   && /tmp/v &` then `curl -fsS localhost:8080/health` should return `{"status":"ok"}` with nothing else
   running; kill it after. Clean up the port first if needed.

2. **Genuinely zero business logic.** `internal/core/domain` holds **only** `errors.go` (the
   `<PREFIX>-8001` ref + `ErrorRefs()` + `NewDatabaseUnavailableError`) and `errorcatalog/`: fail on any
   other file or sub-package (`entity/`, `repository/`, …). Confirm these do **not** exist:
   `internal/core/usecase`, `internal/adapters/gateway`, `internal/adapters/eventbus`, `internal/mocks`,
   `pkg/messaging`, `pkg/accountnumber`, `docs/`. `tests/e2e/` **does** exist: it is the empty
   harness (`helpers/api-client.ts`, `specs/health.e2e.ts` only). Fail if any other `*.e2e.ts`
   names a business resource. Confirm no `.go` file under
   `internal/adapters`, `internal/delivery`, or `pkg` imports `core/usecase` or a `core/domain`
   sub-package (only `dberror.go` imports the domain root, for its error constructor). Spot-check
   that no business term (account, objective, vault, alpha, dopa, as400, customer-info, …) leaks into the
   **service's own** files. There must be **no** `.kiro/skills/` or `.kiro/agents/` tree in the
   scaffolded project (steering only under `.kiro/`).

3. **`/health` + empty handler set.** `internal/delivery/http/router/router.go` registers
   `GET /health` and declares an **empty** `type Handlers struct{}`. `cmd/api/http.go` `buildHandlers()`
   returns `&router.Handlers{}`.

4. **Config is minimal.** `config/config.go`'s `Config` has only `logger`, `service`, `postgres`,
   `redis`, `kafka`: no business upstream sub-structs. `config/config.yaml` matches.
   `logger.service_name` is set (same id as `service.service_id`): `InitLogger` panics if empty.

5. **Steering intact + generic.** `.kiro/steering/` carries the generic guides; the per-layer guides
   still use placeholders (`{{MODULE_PATH}}`, `<context>`). `.kiro/steering/repo-instance.md` reads as an
   **empty service** ("_none yet_" for its contexts, aggregates and external systems), with the real
   module, name, id and prefix in its table. `AGENTS.md` is a real file that points at the steering as the source of truth and does
   not repeat a guide. `CLAUDE.md` is a symlink to it (`readlink CLAUDE.md` prints `AGENTS.md`), and
   `git check-ignore AGENTS.md CLAUDE.md` prints only `CLAUDE.md`.

6. **Identity substituted cleanly.** `go.mod`'s module line is the intended module path;
   `config.yaml`'s `service_id` is the intended id and its `schema` is the intended per-service
   postgres schema; `docker-compose.yaml`'s container name is the intended name;
   `internal/core/domain/errorcatalog/errors.json`'s `prefix` and every code carry the intended
   error prefix. No sentinel (`example.com/neo/service`, `neo-service`, `NEOSVC`, `neoschema`,
   `NZQ`) remains outside `go.sum`, unless the user deliberately chose that value.

7. **Standard images.** `docker-compose.yaml` pins
   `valkey/valkey-bundle:8-alpine`, `postgres:17-alpine`, `apache/kafka:4.1.0`,
   `mockoon/cli:9.7.0` with `placeholder.json`.
   `Dockerfile` uses `public.ecr.aws/docker/library/golang:1.26-alpine` then
   `public.ecr.aws/docker/library/alpine:3.21` (fail on `alpine:latest`).
   `.gitlab-ci.yml` `prepare-mod` / `test` / `lint` use `public.ecr.aws/docker/library/golang:1.26`;
   `e2e-test` uses `docker:28.5.1` + job-scoped `docker:28.5.1-dind` + `node:22-alpine`.
   `.kiro/steering/tooling.md` § *Standard images* has the rule. Fail on
   `apache/kafka:3.7.0`, plain `valkey/valkey:…`, or ECR Hub mirrors for postgres/redis.

8. **GitLab CI shape.** `.gitlab-ci.yml` has `workflow.auto_cancel`, Go module `cache` paths
   (`.go/pkg/mod/`, `.go/bin/`), `prepare-mod` → vendor artifact, `test` with `-mod=vendor` +
   coverage script, **`lint`** (merge requests only, `GIT_DEPTH: "0"`, base from the merge request's SHA variables, runs
   `scripts/lint.sh` like the pre-push hook), **`e2e-test`** (compose up + node:22-alpine `npm ci && npm test`), and `build`
   on **`ec2-shell`** with ECR credential helper. Fail if `build` is still `linux` + DinD +
   manual `docker login` / `create-repository`, or if leftover **top-level** DinD globals
   (`DOCKER_HOST: tcp://docker:2375`, `DOCKER_TLS_CERTDIR`) remain. Job-scoped DinD on
   `e2e-test` is required (linux runners have no host socket).

9. **common-lib v2.3.0 + error catalog.** `go.mod` pins
   `gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2 v2.3.0`.
   `internal/delivery/http/middleware/middleware.go` uses CorrelationId → RequestId →
   LoggingMiddleware → `stdresp.ErrorHandler(catalog)` → Recovery. Fail on `GinErrorHandler`,
   `ServiceIdMiddleware`, `ErrorLoggingMiddleware`, or `GetServiceId`. `cmd/api/app.go` `Run` loads
   the catalog first (`stderr.LoadCatalog(errorcatalog.JSON())` + `Require(domain.ErrorRefs()...)`), returns
   the error on an invalid one, and hands it to `router.New`. If you can run it, a recovered panic
   or a `NewDBError` must render `{ responseCode, errorCode, errorMessage }` (`999`/`<PREFIX>-9001`,
   `005`/`<PREFIX>-8001`).

10. **UUIDv7 by default.** `pkg/idgen` `System()` returns `uuid.Must(uuid.NewV7()).String()`;
    `.golangci.yaml` forbidigo bans every random or time-based `uuid.New…` in core;
    `internal/adapters/repository/postgres/migrations/000001_create_uuid_generate_v7.up.sql` creates
    `uuid_generate_v7()` (no table) and its `down` drops it.

## Output

A short report: each check PASS/FAIL with one line of evidence, then a final verdict, **is this a
clean, empty, runnable skeleton ready to extend?** Call out any business leak, panic-on-boot,
half-gutted file, missing scaffold, or substitution miss. Be specific (file + line). Do not fix
anything: just report.
