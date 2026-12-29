# neo-service

A freshly scaffolded Go microservice on a **hexagonal / DDD** architecture: a pure `domain`
core (encapsulated aggregates, domain services, typed errors, and the centralized driven ports, `repository` + `event`),
an application `usecase` layer (one package per operation), and `delivery` / `adapters` layers
for every inbound (HTTP, Kafka consumer) and outbound (Postgres, Redis, Kafka) integration.
Dependencies point **inward only**: `delivery / adapters → usecase → domain`.

It builds and serves `GET /health` out of the box with **no business domains yet**. Grow it with
the guides in `.kiro/steering/` (start with `INDEX.md`).

## Tech Stack

- Go 1.26 / Gin HTTP framework
- PostgreSQL (`jackc/pgx/v5`, sqlc) + Valkey/Redis (`redis/go-redis/v9`)
- Kafka (`segmentio/kafka-go`): generic producer/consumer primitives in `pkg/lib/kafka`
- mockery (mocks) + golang-migrate (migrations): pinned tool modules under `tools/`
- Docker / Docker Compose / GitLab CI

## Project Structure

```
neo-service/
├── cmd/api/                         # COMPOSITION ROOT (package main): entry + wiring
│   ├── main.go                      #   thin entry point → MustLoad + Run(ctx, cfg)
│   └── app.go http.go               #   start server + best-effort infra + handler wiring
├── config/                          # typed config + loader, beside config.yaml
├── internal/
│   ├── core/
│   │   ├── domain/                  # THE MODEL (per layer: entity/ service/ repository/ event/) , 
│   │   │   │                        #   aggregates, domain services, typed errors + centralized ports (added per domain)
│   │   │   ├── errors.go            #   NZQ error codes (common-lib stderr): only NZQ-8001 so far
│   │   │   └── errorcatalog/        #   errors.json (Appendix-E) embedded + loaded at startup
│   │   └── usecase/                 # ONE operation per package → usecase.go + exec.go (added per domain)
│   ├── delivery/
│   │   └── http/{router,middleware} # inbound HTTP (gin): /health + the middleware chain
│   └── adapters/
│       └── repository/{postgres,redis,cache}   # outbound persistence + cache (low-level clients)
│                                    #   postgres/migrations/000001: uuid_generate_v7() for DB-generated ids
├── pkg/                             # shared low-level libs (no domain logic)
│   ├── cache/valkey/                #   Valkey client
│   ├── clock/  idgen/               #   ambient capabilities (clock, id) + *test fakes
│   └── lib/kafka/                   #   generic Kafka producer/consumer primitives
├── .kiro/steering/                  # the authoritative engineering guide (read INDEX.md first)
├── bruno/  mockoon/                 # API-collection shell + empty Mockoon placeholder
├── tests/e2e/                       # Jest + Playwright-request harness (`GET /health`)
├── tools/                           # pinned tool modules (sqlc, mockery, golang-migrate, …)
├── Makefile  Dockerfile  docker-compose.yaml
├── config/config.yaml               # single committed config (env vars override per env)
└── go.mod
```

`internal/core/usecase`, `internal/adapters/gateway`, the HTTP handlers and everything in
`internal/core/domain` beyond `errors.go` + `errorcatalog/` are added later as domains: a fresh
skeleton has none. The contract for
each layer lives in `.kiro/steering/` (`INDEX.md` lists the guides).

## Getting Started

### Prerequisites
- Go 1.26+
- Private Go module access for `gitlab.awesome-poc-th.com` (`GOPRIVATE` + git credentials), the
  service depends on the org `common-lib`.
- Docker & Docker Compose (only for the full stack)
- `jq` (for pretty-printing log output)

### Run locally (no Docker)
```bash
go run ./cmd/api                       # or: make run-api
curl -sf http://localhost:8080/health  # {"status":"ok"}
```
Postgres is dialed **best-effort**, and Redis and Kafka not yet: the skeleton serves `/health` even with nothing else running.

### Full stack in Docker
```bash
make compose-up        # build image + start postgres/valkey/kafka + the service (:8080)
make compose-down      # tear down (removes volumes)
```

## Make commands

| Command | Description |
|---|---|
| `make run-api` | Run the API server (logs piped through `jq`) |
| `make compose-up` / `make compose-down` | Start / stop the full local stack |
| `make gen` | Regenerate code (sqlc + mocks) |
| `make test-short` | Unit + property tests (no Docker) |
| `make test` | Full Go suite incl. integration (needs Docker) |
| `scripts/lint.sh` | Lint only what this branch added (also the CI `lint` job, and the pre-push hook once you ran `pre-commit install`) |
| `make create-migration NAME=xxx` | Create a new migration |
| `make migration-up` | Apply pending migrations (⚠️ `migration-down`: on SIT/UAT only when the user asks, never on Production) |

## Adding a feature

Follow `.kiro/steering/new-feature-checklist.md`. If a pattern isn't in the steering, ask first and
add the decision to `repo-instance.md` (see `structure.md`). To deliver a Jira card with the `neo`
skill, run `/neo <card>` from the workspace folder that holds this repo, not from inside it.

## Error codes (Appendix-E)

Every error passed to `c.Error` answers the common-lib body `{ "responseCode", "errorCode", "errorMessage" }`
(common-lib v2.3.0 error code standard). Callers branch on `responseCode` for the class and on `errorCode` for the condition.
`errorMessage` is for logs and support, not for customers. Prefix: **`NZQ`**. The catalog is
`internal/core/domain/errorcatalog/errors.json`, loaded at startup (an invalid catalog stops the
service). Startup checks every `domain.ErrorRefs()` entry. The HTTP status follows the response
code; the single error contract is `.kiro/steering/errors.md`.

| Error Code | Response Code | HTTP Status | Message | Condition | Raised By |
|---|---|---|---|---|---|
| NZQ-1001 | 001 | 400 | Mandatory field missing | A required field is absent, null or empty (reserved) | All |
| NZQ-1002 | 001 | 400 | Invalid field format | Malformed JSON, unknown field, wrong JSON kind or value (reserved) | All |
| NZQ-8001 | 005 | 503 | Database unavailable | Postgres is unreachable or a query / transaction failed | All |
| NZQ-9001 | 999 | 500 | Unexpected system error | Any error with no specific code, including a panic (reserved) | All |

## Configuration

A single committed `config/config.yaml` holds local/compose defaults. Every key in it can be
overridden by an environment variable named after its dotted path in upper snake case
(`.` → `_`): e.g. `postgres.host` → `POSTGRES_HOST`. SIT/production inject the full config as
environment variables from the secret manager, so no per-environment YAML file is needed.
