---
inclusion: manual
---

# Repo instance: neo-service

The generic steering guides describe the **pattern**; this file holds the **neo-service
instance** they point to: its real bounded contexts, driven ports, and any decomposed
operation's case-study. Reuse: a new service rewrites *this* file; every other steering file
copies across unchanged (they carry no repo names).

It wins over the generic guides on the facts of this service and where the service differs from them
(`INDEX.md`). To record a difference, name the guide rule it replaces, and set this file to
`inclusion: always` here and in `INDEX.md`.

> **Status: freshly scaffolded.** This service has **no bounded contexts yet**: it builds and
> serves `GET /health` only. Whoever adds the first domain fills in the sections below in the same
> change, with the aggregate, ports, and usecase it adds. Until then they are intentionally empty.

## Bounded contexts (`structure.md`, `domain.md`)

_None yet._ List each context with its aggregates, domain services and usecase packages. Where they go is
in `structure.md`.

## Driven ports (`app.md`)

_None yet._ As the model grows, list the centralized ports here: persistence/cache in `repository`
(e.g. `repository.<Aggregate>Repository`, `repository.Cache`), event-bus in `event`
(`event.EventPublisher`), and each external gateway under `integration/<sys>` (`<sys>.<Upstream>`).

## Decomposed operations (`usecase.md`, `testing.md`)

_None yet._ When an operation grows past one head, record its sub-package split here
(`shared/`, `validation/`, branch openers, …) so the case-study stays discoverable.

## Infrastructure (wired, dormant)

The skeleton ships the infrastructure every service needs, ready for the first domain:

- **Postgres**: `internal/adapters/repository/postgres` (sqlc `db.go` + `transactor` /
  `utilities` / `dberror`); `cmd/api` dials it best-effort so `/health` serves without it.
  `migrations/000001` creates `uuid_generate_v7()` only (no tables yet).
- **Error codes**: `internal/core/domain/errors.go` + `errorcatalog/` (prefix `NZQ`); only
  `NZQ-8001` (database unavailable, raised by `dberror`) until the first domain adds its own.
- **Redis / Valkey**: `internal/adapters/repository/{redis,cache}` + `pkg/cache/valkey`.
- **Kafka**: `pkg/lib/kafka` generic producer/consumer primitives; no topics until a domain
  publishes or consumes (see `messaging.md`).
- **Ambient capabilities**: `pkg/clock`, `pkg/idgen` (+ their `*test` fakes).

## Placeholder values (`structure.md` table)

| Placeholder | This repo |
|---|---|
| `{{MODULE_PATH}}` | `example.com/neo/service` |
| `{{SERVICE_NAME}}` | `neo-service` (service id `NEOSVC`) |
| `<PREFIX>` | `NZQ` (error code prefix: `internal/core/domain/errorcatalog/errors.json`) |
| `<context>` / `<operation>` | _(none yet: filled with the first domain)_ |
| `<Aggregate>` | _(none yet)_ |
| `<Upstream>` | _(none yet)_ |
