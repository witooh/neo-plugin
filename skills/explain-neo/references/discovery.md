# Discovery: where a Neo service keeps its facts

Read the repo's own guide first: `AGENTS.md` / `CLAUDE.md`, `.kiro/steering/structure.md`, `CONVENTION.md`. They tell you where to look. The code decides what is true.

Skip everywhere: `vendor/`, `.git/`, `.claude/`, `*.worktrees/`, `node_modules/`, generated `mocks/` and `sqlc/`, and `.kiro/skills/**` (it can hold a copy of a service template with its own migrations and consumers).

## Repo families

| Family | Binaries | Routes | Usecases | Adapters | Migrations |
| --- | --- | --- | --- | --- | --- |
| Neo hexagonal | `cmd/*/main.go` (`api`, some `consumer`, `cron`, CLIs) | `internal/delivery/http/router/` (transaction: `handler/handler.go`) | `internal/core/usecase/<ctx>/<op>/{usecase,exec}.go` | `internal/adapters/{gateway,repository,eventbus}`, some `repository/{cache,redis}` (customer-settings: `external/http`; transaction: `kafka`) | `internal/adapters/repository/postgres/migrations` |
| Auxiliary clean-arch (consent, e-document, tc) | `cmd/{api,worker}` | `internal/delivery/http/router/router.go` | `internal/usecase` | `internal/infrastructure` | `migrations` |
| Actor-layered (mobile-setting) | `cmd/main.go` | `internal/routes/` | `internal/actor` | `internal/repository`, `internal/outbox` | `db/migrations` |
| Feature-packaged (authentication) | `cmd/main.go` (wiring and routes) | `cmd/main.go` | `internal/<feature>/usecase` | `internal/<feature>/repository` | `database/migrations` |
| Hybrid (customer) | `api/`, `consumer/` | `internal/delivery/http/handler/<res>/routes.go` | `pkg/service` | `pkg/adapter`, `internal/adapters` | `internal/adapters/repository/postgres/migrations` |

A layout that matches no row: find `package main` files and follow their imports. Do not force a family onto it.

Find the migrations dir rather than assume it:

```bash
find "$SRC" -name '*.up.sql' -not -path '*/.kiro/*' -not -path '*/vendor/*' -exec dirname {} \; | sort | uniq -c
```

## Binaries and how they start

```bash
grep -rln --include='*.go' '^package main' "$SRC" | grep -vE '/(tools|vendor|\.kiro)/'
```

- Start method: `Dockerfile` / `Makefile` / `docker-compose*.yml`, then the gateway repo's `services/<svc>/base/{deployment,cronjob}.yaml`. One image can back several workloads, so read `command` and `args`.
- A binary with no manifest is run by hand or not deployed: say which you could prove.
- In-process consumers and schedulers start from `cmd/api` (look for `consumer.go`, goroutines in `app.go`). They are jobs in section 4, not separate boxes.

## Routes

List them yourself from the router with every group prefix resolved. `explaincheck.py` counts `.GET("` style registrations only as a cross-check; a helper such as `r.Handle(method, path, h)` escapes it.

- `/health`, `/livez`, `/readyz`, metrics and swagger are left out of section 4.
- Middleware order and identity headers come from the router setup and `delivery/http/middleware`.

## Gateway and callers

Core: `kong-gateway-coresystems`. Auxiliary: `kong-gateway-auxiliarysystems`. The folder name may differ from the repo name (`payment` for payment-gateway); one service can have several routes and workloads (`httproute-payment*.yaml`, `transaction-consumer`).

| Fact | File |
| --- | --- |
| public path, strip-path, plugins | `gateways/base/httproute-<svc>*.yaml`, then a patch in `gateways/overlays/<env>/` |
| replicas, port, command | `services/<svc>/base/deployment.yaml`, `cronjob.yaml` |
| upstream hosts per env | `services/<svc>/overlays/<env>/secret.yaml`: only host, `*_BASE_URL`, topic-name and on/off lines |

- No route file → the service is not exposed through that gateway. It may still be called in-cluster.
- A caller is proven by its own adapter: search sibling repos for the service's host or path inside `internal/adapters/` (`internal/infrastructure/` in aux), and check that its `cmd/` wires it. A path the caller asks for that this service does not register is a finding.

## Outbound systems

1. List the adapters, then keep those that `cmd/` (or the container package in aux) actually constructs and passes on. An adapter nobody constructs is dead code: a warning, not a box.
2. Read each adapter's real method + path, body and timeout. Config keys alone prove nothing.
3. Kafka: `segmentio/kafka-go`, `franz-go` or `sarama` in `go.mod`. Topic names come from config, schemas from `pkg/messaging` or the producer. Separate what it consumes from what it publishes.
4. A library or compose service with no code path that uses it: draw it dashed ("ไม่ได้ใช้") when a reader would expect it (Kafka, cache), else leave it out.

## Database

Structure comes only from `schema_dump.py`. Meaning comes from:

- the sqlc queries (`queries/*.sql`) and the repository adapter that calls them: who writes and who reads each table;
- domain constants and mappers: what each status value means;
- `COMMENT ON` in migrations: a lead, to be checked against the writers.

A table no query touches is a finding.

## Errors

- The status mapping lives in the error handler (`common-lib` at the version `go.mod` pins, or the repo's own `pkg/response`). Mappings changed between releases, so read the pinned version; the module cache has it:

  ```bash
  (cd "$SRC" && go list -m -f '{{.Dir}}' <common-lib module>)
  ```

  It is outside the repo and cannot be cited: cite the pin in `go.mod` and the line that raises the error.
- Codes live in the domain error file. Keep only those the usecase can reach, including errors from the repository and gateway methods it calls.

## What to look for while tracing (warnings)

- Two systems written in sequence with no shared transaction: say what is left behind when the second fails, and whether a retry is safe.
- Publish before commit, or after commit with no outbox.
- Errors swallowed (`_ =`, log and continue) where the caller gets a success.
- A warning that comes from shared code (a repository, a helper): repeat it on every flow that runs that code.
- A lock, unique index or status check that the flow relies on, or its absence.
- A comment, README or API doc that says something the code does not do.
- Routes, handlers, columns or config that nothing uses.
