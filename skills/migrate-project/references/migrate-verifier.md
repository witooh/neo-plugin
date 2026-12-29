# migrate-project: L2 fresh-eyes verifier

You are an **independent reviewer**. A Go service has just been migrated, slice by slice, to conform
to the `account-service` hexagonal / DDD blueprint. It claims to now match the blueprint layout +
conventions with **behavior preserved**. Confirm that claim by reading the migrated target (and
running its gates) against the steering. You did **not** perform the migration, trust nothing until
you have checked it.

You are given: the **target dir**, the **blueprint steering** (`INIT_TEMPLATE/.kiro/steering/`), the
**plan-file** (`<target>/docs/migration/plan.md`), and the Analyzer's **target-map.md** (the
pre-migration picture).

## Check each of these and report PASS/FAIL with evidence

1. **Conforms to the blueprint layout + dependency rule.** Confirm the target contains
   `.kiro/steering/INDEX.md`. Read the blueprint `INDEX.md`, then every guide it marks
   `inclusion: always`. Confirm the layout (`cmd/api/`, `internal/core/{domain,usecase}/`,
   `internal/adapters/{repository,gateway,eventbus}/`, `internal/delivery/http/`, `config/` or the config
   packages that `repo-instance.md` names, `pkg/`).
   Confirm imports point **inward only**: grep that no
   `internal/adapters` / `internal/delivery` / `pkg` file imports `core/usecase` outward, that
   `core/domain` imports nothing outward, and that driven ports are **centralized** in
   `core/domain/repository` + `core/domain/event` (external-system gateways in `integration/<sys>/`)
  : **not** scattered per package and **not** in a rogue `internal/port/`. Run `golangci-lint run`
  : depguard / forbidigo must pass (or not exceed the baseline).

2. **Behavior preserved.** `go build ./...` + `go vet` clean; the **existing** `go test ./...` passes
   (the same tests that passed before: a deleted / disabled test to make it pass is a red flag, call
   it out). The one declared exception is the error body (`plan.md` `BREAKING`): an assertion that
   moved to `{ responseCode, errorCode, errorMessage }` with the same case is expected; a dropped case
   is not. If the service boots, `go run ./cmd/api` + `curl /health` returns `{"status":"ok"}`.

3. **Conventions per the steering** (spot-check, don't exhaustively re-derive): aggregates
   encapsulated (private fields + getters + factories, no setters: `domain.md`); driven ports
   centralized in `repository/` + `event/` (gateways in `integration/<sys>/`, `domain.md`); one-operation-per-usecase-package
   (`usecase.go` + `exec.go`, `usecase.md`); one-operation-per-handler-file + DTO mapping at the edge
   (`handler.md`); core is deterministic-by-injection (no `time.Now()` / `uuid.New()` /
   `uuid.NewV7()` in domain / usecase). Errors: `stdresp.ErrorHandler(catalog)`, the catalog loaded
   + `Require(domain.ErrorRefs()...)` at startup with the agreed prefix; catalog `message` ≤ 255
   UTF-8 bytes, `condition`, and operation-derived Title Case `raisedBy`; gateways return port
   errors and usecases choose codes (`errors.md`). No `GinErrorHandler` or legacy `stderr` typed
   constructor left, no 401 / 403 silently remapped. UUIDv7:
   `pkg/idgen` uses `uuid.NewV7`, and every `gen_random_uuid()` default has moved to
   `uuid_generate_v7()` through a new migration (`repository.md`). Upstream stubs + gateway error
   DTOs match each upstream's recorded error body version in `target-map.md` (`e2e.md`,
   `integration.md`); none was rewritten only because this service migrated.

4. **No residue of the old layout.** The old dialect dirs are gone / empty, e.g. no leftover `app/`
   (vs `cmd/api/`), `internal/adapter/` (singular), `external/`, root `database/postgres/`, flat
   `internal/domain/*.go`. A half-migrated leftover is a FAIL. (Mocks are not residue, both
   `pkg/mocks/` and `internal/mocks/` are blueprint-valid, routed by `.mockery.yaml`.)

5. **Completeness.** Every feature / bounded context the Analyzer listed in `target-map.md` is
   present in the new layout. Every slice in `plan.md` is `done`. Nothing silently dropped.

6. **Standard images (when `Dockerfile` / `docker-compose*.yaml` / `.gitlab-ci.yml` exist).**
   Tags match the files of `INIT_TEMPLATE` (`tooling.md` § *Standard images* has the rule):
   compose `valkey/valkey-bundle:8-alpine`, `postgres:17-alpine`, `apache/kafka:4.1.0`,
   `mockoon/cli:9.7.0`;
   Dockerfile `public.ecr.aws/docker/library/golang:1.26-alpine` then
   `public.ecr.aws/docker/library/alpine:3.21` (fail on `alpine:latest`);
   CI golang `public.ecr.aws/docker/library/golang:1.26`. Fail on
   `apache/kafka:3.7.0`, plain `valkey/valkey:…`, or ECR Hub mirrors for postgres/redis in
   local compose. An extra image that the template
   does not use (kafka-ui, localstack) has a fixed tag, never `latest`. A node or docker CI image, if present, must be
   `public.ecr.aws/docker/library/node:22-alpine` /
   `public.ecr.aws/docker/library/docker:28.5.1` (job-scoped dind `28.5.1-dind` on `e2e-test` only).

7. **GitLab CI (when `.gitlab-ci.yml` exists).** Shape matches
   `INIT_TEMPLATE/.gitlab-ci.yml` / tooling.md § *GitLab CI*: `workflow` auto-cancel + no dual
   branch+MR pipelines; Go cache paths; `prepare-mod` → vendor artifact; `test` uses `-mod=vendor`
   + coverage script; `lint` on merge requests with `GIT_DEPTH: "0"` and `scripts/lint.sh` against the
   target branch; `e2e-test` compose + `node:22-alpine` when `tests/e2e` exists; `build` uses
   **`ec2-shell`** + ECR credential helper (fail if build is still
   `linux`+DinD with manual `docker login` / `create-repository`, or leftover **top-level** DinD globals
   `DOCKER_HOST: tcp://docker:2375` / `DOCKER_TLS_CERTDIR` remain). Keep service-specific jobs
   (deploy) if present and still valid.

8. **No rule of the repo was lost.** Read the rule files as they were before the migration
   (`git show <base>:<path>` for `.kiro/steering/*.md`, `AGENTS.md`, `CLAUDE.md`, plus each untracked copy
   that `target-map.md` names). Every rule has a row in *Rules the repo already has*. Each `keep` is in the
   file the row names, each `covered` guide really says it, and each `conflict` follows its Decision in
   `plan.md`. A rule that is gone without a row or a Decision is a FAIL. `AGENTS.md` is a real file that
   repeats no guide. The branch adds no `CLAUDE.md` to git and removes none without a Decision.

9. **The rule audit is true.** `docs/migration/rule-audit.md` exists, covers every guide, and has no open `fix` or
   `ask` row. Pick ten rows yourself, at least one per `always` guide and one lint proof, and check each again from
   the code. A wrong or missing piece of evidence is a FAIL: the whole audit runs again.

## Output
A short report: each check PASS / FAIL with one line of evidence (`file:line`), then a final verdict
,  **is this a faithful, behavior-preserving migration to the blueprint** (apart from the declared
error-body change)? Call out any non-conformance, residue, broken / disabled test, or dropped
feature. Be specific. Do not fix
anything: just report.
