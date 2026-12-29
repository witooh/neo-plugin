---
inclusion: always
---

# Steering Index

Start here. Read every guide marked `always` before any work. Before you read or change a file, read
the guide whose pattern matches its path. `manual` guides are for when you need them.

This is the only list of the guides. When you add or change one, keep its row equal to its frontmatter.

## What belongs in a guide

Directions and rules only: where code goes, who may import whom, who owns what, what is forbidden, what
things are named, and what must pass before work is done.

- **If a line would have to change because a requirement changed, it does not belong here.** Put it in the
  code, a test, the config or the README.
- No code samples and no manual for a tool. The code, the config files and the tool's own docs show that.
- One rule stands in one guide, and the others point to it. A rule that lint checks gets one short line.
- The generic guides are the same in every service. What holds for one service only goes in its
  `repo-*.md`, which names the rule it replaces.

## When two sources disagree

1. A fact about this service, or a place where it differs from the generic guides, follows `repo-*.md`. That
   holds for errors too, when the file names the rule it replaces.
2. Any other question about errors follows `errors.md`.
3. When existing code breaks a rule, new code follows the rule. Do not copy the old code, and report it.
4. Anything else is a mistake in the guides. Ask which rule holds, write the answer in `repo-instance.md`, and
   report the wrong guide, so that the template gets fixed.

## The guides

| Guide | `inclusion` | `fileMatchPattern` | Covers |
|---|---|---|---|
| `INDEX.md` | `always` | | this list |
| `structure.md` | `always` | | layers, placement, the rules, owners, logging, when work is done |
| `errors.md` | `always` | | which error code, and who raises, maps and renders it |
| `domain.md` | `fileMatch` | `**/internal/core/domain/**` | aggregates, value objects, domain services, ports, events |
| `usecase.md` | `fileMatch` | `**/internal/core/usecase/**` | one operation per package, splitting a large one |
| `handler.md` | `fileMatch` | `**/internal/delivery/http/**` | handlers, DTOs, middleware, router |
| `messaging.md` | `fileMatch` | `**/internal/delivery/consumer/**`, `**/internal/adapters/eventbus/**`, `**/pkg/messaging/**` | Kafka consumer, publisher, wire contract |
| `integration.md` | `fileMatch` | `**/internal/core/domain/integration/**`, `**/internal/adapters/gateway/**`, `**/internal/adapters/repository/cache/**` | a port to an external system or cache, and its adapter |
| `repository.md` | `fileMatch` | `**/internal/adapters/repository/**`, `**/*.sql`, `sqlc.yaml` | Postgres adapter, transactions, migrations, schema and id rules |
| `app.md` | `fileMatch` | `**/cmd/**`, `**/config/**` | wiring, startup, shutdown, typed config |
| `testing.md` | `fileMatch` | `**/*_test.go` | unit and property tests, mocks, where a test goes |
| `e2e.md` | `fileMatch` | `**/tests/**`, `**/mockoon/**` | black-box tests and upstream stubs |
| `tooling.md` | `fileMatch` | `Makefile`, `tools/**`, `scripts/**`, `.mockery.yaml`, `.golangci.yaml`, `.golangci.yml`, `**/Dockerfile`, `docker-compose*.yaml`, `.gitlab-ci.yml` | make target traps, lint, mocks, CI, image versions |
| `bruno.md` | `fileMatch` | `**/bruno/**` | the API request collection |
| `new-feature-checklist.md` | `manual` | | the order of the steps to add a feature |
| `repo-instance.md` | `manual` | | the real names of this service, and where it differs from the generic guides |
