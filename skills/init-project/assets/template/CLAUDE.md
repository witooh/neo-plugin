# CLAUDE.md

Guidance for Claude Code in this repository: a hexagonal / DDD Go service, freshly scaffolded. It builds
and serves `GET /health`, and it has no business domains yet.

## Read the steering first

`.kiro/steering/` is the engineering guide. When it disagrees with another doc, the steering wins. Claude
Code does not load it by itself, so do this in every session:

1. Read `.kiro/steering/INDEX.md`, then every guide it marks `always`.
2. Before you read or change a file, read the guide whose pattern in `INDEX.md` matches its path. A guide
   also applies to a folder that does not exist yet.
3. To add a feature, follow `new-feature-checklist.md`. For the real names in this service, read
   `repo-instance.md`.

To deliver a Jira card with the `neo` skill, run `/neo <card>` from the workspace folder that holds this
repo, not from inside it. In a session opened here, work from the steering.

## Commands

```bash
go run ./cmd/api                # serves :8080; Postgres and Redis are best-effort
make run-api                    # the same, with logs through jq
curl localhost:8080/health      # {"status":"ok"}

go test ./internal/core/usecase/<context>/<operation>/...    # one package, while you work
make test-short                 # unit and property tests, no Docker
make test                       # everything, needs Docker
scripts/lint-new.sh             # lint only what this branch added

make gen                        # sqlc and mockery
make compose-up                 # rebuild and start service, postgres, valkey, kafka; apply migrations
make compose-down               # stop it and delete its volumes
make create-migration NAME=x    # a new file in internal/adapters/repository/postgres/migrations
make migration-up               # apply (⚠️ migration-down: on SIT/UAT only when the user asks, never on Production)
```

`structure.md` § *Before you call it done* has the final checks, and `e2e.md` says when to run e2e locally.

## What the code does not tell you

- Never edit generated code: `internal/adapters/repository/postgres/sqlc/**`, `internal/mocks/**`,
  `pkg/mocks/**`. Change the source and run `make gen`.
- Never create or alter a table by hand. Schema changes go through golang-migrate.
- Never commit `vendor/` or secrets (`.env*`, keys, `credentials*`).
- An env var overrides a key in `config/config.yaml` by its dotted path in upper snake case:
  `postgres.host` → `POSTGRES_HOST`. The committed values are docker-network hostnames, so a local
  `go run` that needs the database sets `POSTGRES_HOST=localhost`. The Dockerfile bakes the file into the
  image, so rebuild after you change it.
- `bruno/` is generated from the code with the `bruno` skill. The code is the source of truth.
