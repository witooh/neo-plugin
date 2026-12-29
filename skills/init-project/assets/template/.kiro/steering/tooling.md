---
inclusion: fileMatch
fileMatchPattern: ["Makefile", "tools/**", "scripts/**", ".mockery.yaml", ".golangci.yaml", ".golangci.yml", "Dockerfile", "docker-compose*.yaml", ".gitlab-ci.yml"]
---

# Tooling

The files themselves show what each target, linter and job does. This guide has what they do not show:
the reasons, the traps and the versions to keep.

## Make targets: the traps

- `make test` runs everything, including the Docker-backed tests. `make test-short` skips those, and so
  does CI.
- `make test-cover` is a gate, not a report. When it is short, add tests. Widening the exclusion list in
  `scripts/check-coverage.sh` only hides the gap.
- `make compose-up` rebuilds the image, applies the migrations and deletes `vendor/`. Do not run it next
  to `make test`.
- `make test-e2e` does **not** rebuild when something already answers on `:8080/health`, which may be old
  code or another service. Run `make compose-up` first.
- `make migration-down` is `down -all`: it reverts every migration. On SIT or UAT run it only when the
  user asks for it. Never run it against Production.
- `make gen` deletes the generated folders before it writes them, so hand edits are lost.
- There is no `make lint` or `make sqlc`. Use `scripts/lint.sh` and `make db-gen`.

## Lint

`scripts/lint.sh` reports the issues on lines that this branch changed since it left its target
branch. The pre-push hook (install it once with `pre-commit install`) and the CI `lint` job both run it. It
compares with `origin/develop`, or `origin/main` when there is no `develop`, and CI sets `LINT_BASE` to the
merge request's base commit. Comparing with `HEAD` would miss everything already committed.

It cannot see an issue on a line you did not change: a file moved into another layer, a function whose
last caller you removed, a `switch` that misses your new enum value. After such a change, lint the whole
repo with `scripts/lint.sh --new-from-merge-base=`.

- `depguard` and `forbidigo` in `.golangci.yaml` are the machine form of the rules in `structure.md`.
  Change both files together when you add a layer or allow an exception.
- A `deny` path that names no package checks nothing, and lint stays green. When the config lives elsewhere
  (`cmd/<binary>/config`), deny each of those packages in the rules `core` and `pkg` instead of `config`.
- The clock, uuid, `rand` and environment rules of `forbidigo` apply to `internal/core/**` only. Its
  `Fatal` / `Panic` rule applies everywhere outside `cmd/`. Test files are free of both, and may drop an
  error with `_`.
- `nilnil` skips `internal/adapters/**`, where an optional read that finds nothing returns `(nil, nil)`.
- `nolintlint` fails on a `//nolint` without a linter name or a reason, and on one that hides nothing.
  `scripts/lint.sh` itself fails on the ignore comments that `nolintlint` cannot report. Neither can judge a
  reason, so a review reads each one: `git grep -n nolint -- '*.go'`.
- `gocritic` sees commented-out code only inside a function body, so a review looks for a whole function or
  test that is commented out.
- The message of a rule says what to do instead, because the next reader is often an agent that acts on it.
- The linter set is small on purpose: each one checks a rule of these guides or finds a bug. The
  only naming check is `errname` (`ErrX` for a sentinel, `XError` for a type), so snake_case usecase packages pass. Before you add one, count what it
  reports on the whole repo. Do not add a linter that floods the existing code.
- After you change a rule, write code that breaks it and check that the linter reports it.
- The pinned golangci-lint must support the Go version in `go.mod`. v2.16.0 needs Go 1.26.0 or newer.

## Mocks

`.mockery.yaml` starts with `pkg` only. Add an entry when the first interface of a layer appears, so the
mock tree mirrors the source tree, then run `make mock-gen`. After the first
run, `go mod tidy` adds the module that the mocks need (`stretchr/objx`), or the build fails:

```yaml
  {{MODULE_PATH}}/internal/core/domain:
    config: { all: true, dir: 'internal/mocks/domain{{ trimPrefix "internal/core/domain" .InterfaceDirRelative }}' }
  {{MODULE_PATH}}/internal/adapters/eventbus:
    config: { all: true, dir: 'internal/mocks{{ trimPrefix "internal/adapters" .InterfaceDirRelative }}' }
```

## Tool modules

Each tool has its own module under `tools/` (golang-migrate, golangci-lint, govulncheck, mockery, sqlc), so
its dependencies stay out of the service's `go.mod`. Run one with
`go tool -modfile=tools/<tool>/go.mod <tool>` (golang-migrate's tool is named `migrate`). That form fails with "inconsistent vendoring" while
`vendor/` exists. `vendor/` is generated and gitignored, so delete it and run the command again.

## Dockerfile

The build uses `-mod=vendor`, so `vendor/` must exist before `docker build`. `make compose-up` and the CI
`prepare-mod` job create it. The image also contains `config/config.yaml`, and environment variables
override its values.

## GitLab CI

Keep these properties when you change `.gitlab-ci.yml`:

- **`workflow`** skips the branch pipeline while a merge request is open, so runners do not do the same
  work twice. A new commit cancels only the running jobs marked `interruptible: true`.
- **`prepare-mod`** publishes `vendor/`, so later jobs need no access to private modules.
- **`test`** runs with `-short` and then the coverage gate.
- **`lint`** runs on merge requests only. It needs the full history (`GIT_DEPTH: "0"`), because the default
  shallow clone may not reach the commit where the branch left its target.
- **`e2e-test`** needs Docker-in-Docker, because the `linux` runners have no host socket. Keep its
  `DOCKER_*` variables on the job. At the top level they break the other jobs. The job does not migrate the
  database: add that step after `docker compose up` when the service gets its first table.
- **`build`** runs on `ec2-shell` with the host socket and the ECR credential helper, which is faster than
  Docker-in-Docker with `docker login`. It is not interruptible, so no image is half pushed. The ECR
  repository is created elsewhere, never from CI.

## Standard images

Use these versions in every `FROM`, `image:` and test container. Do not invent a tag or switch to another mirror.

| Use | Image |
|---|---|
| CI Go jobs | `public.ecr.aws/docker/library/golang:1.26` |
| Dockerfile builder | `public.ecr.aws/docker/library/golang:1.26-alpine` |
| Dockerfile final stage | `public.ecr.aws/docker/library/alpine:3.21` (never `latest`) |
| CI e2e runner | `public.ecr.aws/docker/library/node:22-alpine` |
| CI Docker CLI, and its service | `public.ecr.aws/docker/library/docker:28.5.1`, `…/docker:28.5.1-dind` |
| GitLab runner helper | `registry.gitlab.com/gitlab-org/gitlab-runner/gitlab-runner-helper:x86_64-v19.3.0` |
| Compose Postgres | `postgres:17-alpine` |
| Compose cache | `valkey/valkey-bundle:8-alpine` (not plain `valkey`, not `redis`) |
| Compose Kafka | `apache/kafka:4.1.0` |
| Compose stubs | `mockoon/cli:9.7.0` |
| Optional: topic browser | `ghcr.io/kafbat/kafka-ui:latest` |
| Optional: migration runner | `migrate/migrate:v4.18.1` |
| Optional: AWS mock | `localstack/localstack:3.4` |
