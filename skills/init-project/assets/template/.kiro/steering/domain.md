---
inclusion: fileMatch
fileMatchPattern: "**/internal/core/domain/**"
---

# Domain Layer

The model: pure business rules, with no HTTP, SQL, log or framework type. `structure.md` says which folder each
kind of code goes in.

## Aggregates

- **All fields are private.** Read through getters, create with `New<Aggregate>`, and change state only through a
  command method named by its intent (`Activate`, `ApplyFinalRate`). There is no setter, not even for one field.
- **A command protects the invariants** and returns a coded domain error when it may not run.
- **`Restore<Aggregate>` rebuilds an aggregate from stored data** and skips the checks. Only a repository, an
  `UnmarshalJSON` and a test may call it.
- **It holds persisted state only.** The usecase returns a value that was only resolved during the operation
  next to the aggregate (`usecase.md`).
- `New` and `Restore` take an exported `…Param` struct. A field that the database fills stays empty in `New`.
- **An aggregate that is marshalled to JSON, for a cache or an event, needs its own `MarshalJSON` and
  `UnmarshalJSON`.** Private fields give `{}` without an error, and so does a `MarshalJSON` with a pointer receiver
  on a value.

## Value objects

Immutable, with value receivers and a factory. No command, and no `Restore` unless it is stored on its own.

## Domain services

Package functions without state, one file per service. They take entities, values and ports, and return a result or
a coded domain error. They do no IO of their own.

## Ports

- One interface per file, in terms of `entity` types, never rows or wire types.
- When two contexts need a port with a similar name, prefix the file and the interface with the context.
- A required read that finds nothing returns a sentinel declared beside the port (`Err<Aggregate>NotFound`).
- A port to an external system has its own package (`integration.md`).

## Events

A domain event is an exported struct with exported fields. The publisher maps it to the wire contract
(`messaging.md`).
