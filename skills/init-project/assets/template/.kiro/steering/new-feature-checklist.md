---
inclusion: manual
---

# New Feature Checklist

Work from the domain outward, so that each layer compiles against the one below. The guide in each step has the
rules.

1. [ ] **Domain** (`domain.md`): the aggregate or value object, its commands, and the rules that no single aggregate
   owns.
2. [ ] **Errors** (`errors.md`): the new codes, with their catalog rows.
3. [ ] **Ports** (`domain.md`, `integration.md`): what the usecase needs from a database, a cache, an event bus or
   another system.
4. [ ] **Persistence** (`repository.md`): a new migration, the queries, `make db-gen`, the adapter. With the first
   table, add the migration step to the CI job `e2e-test` (`tooling.md`).
5. [ ] **Usecase** (`usecase.md`): `usecase.go`, then `exec.go`.
6. [ ] **Gateway** (`integration.md`): the adapter for a new port, and the upstream's stub (`e2e.md`).
7. [ ] **Input** (`handler.md` or `messaging.md`): the endpoint with its DTOs and route, or the event with its case.
8. [ ] **Wiring and config** (`app.md`): build it in `cmd/<binary>`, and add each new key to `config.yaml`.
9. [ ] **Tests** (`testing.md`, `e2e.md`): `make mock-gen`, unit tests beside each step, and an e2e spec for the
   endpoint.
10. [ ] **API collection** (`bruno.md`): the request and its contract.
11. [ ] **Names** (`repo-instance.md`): a new context or external system.
12. [ ] **Finish** (`structure.md` § *Before you call it done*).
