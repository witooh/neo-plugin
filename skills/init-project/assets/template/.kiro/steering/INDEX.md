---
inclusion: always
---

# Steering Index

Start here. Read every guide marked `always` before any work. Before you read or change a file, read
the guide whose pattern matches its path. `manual` guides are for when you need them.

This is the only list of the guides. When you add or change one, keep its row equal to its frontmatter.

## When two guides disagree

1. A fact about this service, or a place where it differs from the generic guides, follows `repo-*.md`. That
   holds for errors too, when the file names the rule it replaces.
2. Any other question about errors follows `errors.md`.
3. Anything else is a mistake in the guides. Ask which rule holds, write the answer in `repo-instance.md`, and
   report the wrong guide, so that the template gets fixed.

## The guides

| Guide | `inclusion` | `fileMatchPattern` | Covers |
|---|---|---|---|
| `INDEX.md` | `always` | | this list |
| `structure.md` | `always` | | layers, placement, the rules, logging, when work is done |
| `errors.md` | `always` | | the error body, codes, catalog, and who maps what in each layer |
| `domain.md` | `fileMatch` | `**/internal/core/domain/**` | aggregates, value objects, domain services, ports, events |
| `usecase.md` | `fileMatch` | `**/internal/core/usecase/**` | one operation per package, splitting a large one |
| `handler.md` | `fileMatch` | `**/internal/delivery/http/**` | handlers, DTOs, middleware, router |
| `messaging.md` | `fileMatch` | `**/internal/delivery/consumer/**`, `**/internal/adapters/eventbus/**`, `**/pkg/messaging/**` | Kafka consumer, publisher, wire contract |
| `integration.md` | `fileMatch` | `**/internal/core/domain/integration/**`, `**/internal/adapters/gateway/**`, `**/internal/adapters/repository/cache/**` | a port to an external system or cache, and its adapter |
| `repository.md` | `fileMatch` | `**/internal/adapters/repository/**`, `**/*.sql`, `sqlc.yaml` | Postgres adapter, sqlc, migrations, schema and id rules |
| `app.md` | `fileMatch` | `**/cmd/api/**`, `**/config/**` | wiring, startup, typed config |
| `testing.md` | `fileMatch` | `**/*_test.go` | unit and property tests, mocks, where a test goes |
| `e2e.md` | `fileMatch` | `**/tests/**`, `**/mockoon/**` | black-box tests and upstream stubs |
| `tooling.md` | `fileMatch` | `Makefile`, `tools/**`, `scripts/**`, `.mockery.yaml`, `.golangci.yaml`, `.golangci.yml`, `Dockerfile`, `docker-compose*.yaml`, `.gitlab-ci.yml` | make target traps, lint, mocks, CI, image versions |
| `bruno.md` | `fileMatch` | `**/bruno/**` | the API request collection |
| `new-feature-checklist.md` | `manual` | | the steps to add a feature, from domain to tests |
| `repo-instance.md` | `manual` | | the real contexts, ports and names of this service |
