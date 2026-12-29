---
inclusion: manual
---

# New Feature Checklist

A linear, inside-out procedure for adding a feature. Work **domain → outward**, so each
layer compiles against the one beneath it. Each step links to the layer guide that loads
when you open those files.

## 1. Domain (`domain.md`)
- [ ] Add/extend the **aggregate** (private fields, `New`/`Restore` factories, command methods) or **value object**. No setters.
- [ ] A value resolved during the op but **not persisted** (response-only) → return it from the **usecase**, not as an aggregate field (no transient field + re-attach).
- [ ] If logic spans aggregates → a **domain service** package function (no IO/log).
- [ ] Add new rejection codes, domain constructors, and `ErrorRefs()` entries with their catalog rows (`message` ≤ 255 bytes, `condition`, operation-derived `raisedBy`); follow `errors.md`.
- [ ] New persistence need → add a method to the **repository interface** in the centralized `repository` package (`internal/core/domain/repository`, speaks in aggregates).
- [ ] New event → define it in the `event` package (`internal/core/domain/event/events.go`).
- [ ] ⚠️ If the aggregate is `json.Marshal`-ed anywhere (cache/event), add/update `Marshal/UnmarshalJSON`.

## 2. Driven port (`integration.md`)
- [ ] New external dependency → add a narrow interface + its data contracts in its integration context, `internal/core/domain/integration/<sys>/gateway.go`. (A non-gateway driven port, cache / publisher / generator, lives in the centralized `repository` (or `event`) package, e.g. `repository/cache.go`.)

## 3. Repository (`repository.md`)
- [ ] Schema change → a **new** migration (never edit a shipped one). First table → also add the migration step to the CI `e2e-test` job (`tooling.md`).
- [ ] Add the query in `queries/*.sql`; `make db-gen` to regenerate. It reads the tables from the migrations.
- [ ] Implement the new interface method in `postgres/<aggregate>.go`; map rows via `Restore<Aggregate>`; wrap errors with `NewDBError`.

## 4. Usecase (`usecase.md`)
- [ ] Create the package `internal/core/usecase/<context>/<operation>/`.
- [ ] `usecase.go`: `<Op>Usecase` interface (`Exec`) + `Params` + unexported `usecase` + `New(Params) <Op>Usecase`.
- [ ] `exec.go`: implement `Exec`; co-locate request/result models + private helpers; log at the boundary with `logger.Context(ctx)` + event names + `logger.Err(err, category)`; map port errors to domain constructors and pass through already-coded errors (`errors.md`). If the op yields a response-only value resolved in-flow, return it alongside the aggregate (`(*Aggregate, <value>, error)`), don't stash it on the aggregate.

## 5. Gateway adapter (`integration.md`): only if step 2 added a gateway port
- [ ] Implement the port in `internal/adapters/gateway/<sys>/http` (`NewHTTPAdapter → <sys>.<Upstream>`); map wire DTO → integration type; translate upstream failures into port sentinels / typed errors, never catalog codes (`errors.md`).
- [ ] `make mock-gen` for the port's mock (`testing.md`), and a stub for the upstream (`e2e.md`).

## 6. Inbound adapter (`handler.md` / `messaging.md`)
- [ ] HTTP: add `handler/<resource>/<operation>.go`, the request/response DTOs and mapper in `dto/<resource>.go`, and the route in `router/<resource>.go` (`register<Resource>`). Use a `UC`-suffixed field if it would collide with the method name.
- [ ] Event-driven: add the case in the consumer `processor` + the `eventid` enum; map the transport DTO to usecase inputs.

## 7. Wiring (`cmd/api`, `app.md`)
- [ ] In `cmd/api/http.go` `buildHandlers` (or `consumer.go`): construct the usecase via `New(Params{...})` and inject it into the handler/processor. Import the centralized `repository` / `event` ports it needs (alias only integration packages whose name collides with a handler, e.g. `dm<sys>`).
- [ ] `cmd/api/adapters.go`: construct any new outbound adapter (`app.md` says what it returns).
- [ ] Add the handler to `router.Handlers` (see `handler.md`).

## 8. Config (`app.md`)
- [ ] Add config fields for any new dependency; pass them via the adapter's `Config` (don't read globals inside the adapter).

## 9. Tests (`testing.md` unit · `e2e.md` e2e + stubs)
- [ ] Unit: table tests for the usecase + domain logic against the mockery mocks (cover rejection paths).
- [ ] E2e: a spec arranging the upstream stub, calling the endpoint, asserting the envelope + side effects.

## 10. Tooling + verify (`tooling.md`)
- [ ] `make mock-gen` if a mocked interface changed. New layer → add its entry to `.mockery.yaml`.
- [ ] While you work, test only the packages you changed, once. At the end, run the set in `structure.md` § *Before you call it done* once, including `make test`.
- [ ] Risky change (money movement, migrations, authentication, a contract between services) → `make compose-up`, then only the e2e specs that cover it (`e2e.md`).

## 11. API collection (`bruno.md`)
- [ ] A new or changed endpoint, or a changed error of one → add or update its request under `bruno/<resource>/` with the `bruno` skill (contract in `docs:`).
