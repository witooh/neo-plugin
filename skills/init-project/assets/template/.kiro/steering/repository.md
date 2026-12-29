---
inclusion: fileMatch
fileMatchPattern: ["**/internal/adapters/repository/**", "**/*.sql", "sqlc.yaml"]
---

# Repository Layer

Implements the persistence ports on PostgreSQL through sqlc. It stores and rebuilds, and it decides nothing.

## Adapter

- One file per aggregate in `internal/adapters/repository/postgres/`. `New<Aggregate>Repository` returns the port. Only
  a type that satisfies two ports returns itself.
- Map a row to an aggregate only through `Restore<Aggregate>`, never with a struct literal.

## Failures

| What happened | Return |
|---|---|
| an optional read finds nothing | `(nil, nil)` |
| a required read finds nothing | the sentinel beside the port (`domain.md`) |
| a constraint that the caller must react to | a sentinel of the port, after `IsDuplicateEntryError` |
| anything else from the driver | `NewDBError(err)` |

Before the first write that is not safe to repeat, give the database a `006` code too: after a failed commit the
outcome is unknown.

## Transactions

- A repository method owns its transaction and runs its steps in `Transactor.Execute`.
- Every query that can run inside a transaction must join it. Get the queries through one helper that reads the
  transaction from `ctx`, never from the repository's own field.
- `Execute` returns a failed begin or commit without a code, so its caller wraps that with `NewDBError`. An error with
  a code, or a sentinel, passes through as it is.

## Schema

- **A shipped migration never changes.** Every schema change is a new one (`make create-migration NAME=…`).
- **This service owns one schema** in a shared database. Everything is in it, `schema_migrations` too, and
  nothing is in `public`.
- **Ids are UUIDv7.** One that the code makes comes from `idgen.Generator`. One that the database makes defaults to
  `uuid_generate_v7()` from migration `000001`, never `gen_random_uuid()`.
- **Reference data is a migration** that can run again (`ON CONFLICT DO NOTHING`). There is no separate seed file.
- Queries are named `<Verb><Aggregate>[By<Key>]`.
