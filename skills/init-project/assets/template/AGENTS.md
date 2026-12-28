# AGENTS.md

Guidance for every coding agent in this repository. Commit and edit only this file. `CLAUDE.md` is a symlink to
it that git ignores, so a new clone or worktree does not have one. Make it with `ln -s AGENTS.md CLAUDE.md`
when your agent needs it.

This is a hexagonal / DDD Go service, freshly scaffolded. It builds and serves `GET /health`, and it has no
business domains yet.

## Read the steering first

`.kiro/steering/` is the engineering guide. When it disagrees with this file or another doc, the steering
wins. Only Kiro loads it by itself. In any other agent, do this in every session:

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
POSTGRES_HOST=localhost go run ./cmd/api    # when it needs the database: config.yaml holds docker hostnames
make run-api                    # serves :8080, with logs through jq
curl localhost:8080/health      # {"status":"ok"}

go test ./internal/core/usecase/<context>/<operation>/...    # one package, while you work
make test-short                 # unit and property tests, no Docker
make test                       # everything, needs Docker
scripts/lint.sh                 # lint only what this branch added

make gen                        # sqlc and mockery
make compose-up                 # rebuild and start service, postgres, valkey, kafka; apply migrations
make compose-down               # stop it and delete its volumes
make create-migration NAME=x    # a new file in internal/adapters/repository/postgres/migrations
make migration-up               # apply (⚠️ migration-down: on SIT/UAT only when the user asks, never on Production)
```

`structure.md` § *Before you call it done* has the final checks, and `e2e.md` says when to run e2e locally.

## Rules of this repo

_None yet._ Add a rule here only when every session needs it and no guide holds it. A rule about one layer or
path belongs in `.kiro/steering/`.
