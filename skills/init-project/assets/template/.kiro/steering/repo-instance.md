---
inclusion: manual
---

# Repo instance: neo-service

The real names of this service, and the places where it differs from the generic guides. A new service rewrites
only this file and its row in `INDEX.md`.

When you record the first difference, name the rule it replaces, and set this file to `inclusion: always` here and
in `INDEX.md`. Business rules and requirements do not go here (`INDEX.md`).

## Names

| Placeholder | This repo |
|---|---|
| `{{MODULE_PATH}}` | `example.com/neo/service` |
| service, service id | `neo-service`, `NEOSVC` |
| `<PREFIX>` | `NZQ` |
| `<binary>` | `api` |
| `<context>` | _none yet_ |
| `<Aggregate>` | _none yet_ |
| `<sys>` | _none yet_ |

## Split operations (`usecase.md`)

_None yet._

## Differences from the generic guides

_None yet._

## Not wired yet

The template ships more than it uses. `cmd/api` opens only Postgres, and `/health` answers without it. The Valkey client
and cache, the Kafka client in `pkg/lib/kafka`, `pkg/clock` and `pkg/idgen` wait for the first feature that needs them.
