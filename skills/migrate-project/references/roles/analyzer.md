# Role: Analyzer (role-id: analyzer)

Read first: `<MIGRATE_DIR>/references/preamble.md`. You are **read-only**: you map the target, you
never change it.

## Scope
Produce `<target>/docs/migration/target-map.md` (shape: `<MIGRATE_DIR>/references/templates/target-map-template.md`): a precise picture of the target service's **current** structure plus the **delta**
to the blueprint. The Mapper turns your map into the slice plan: be accurate, not exhaustive.

## Read the blueprint first
Read `INIT_TEMPLATE/.kiro/steering/structure.md`: the layers + the inward-only dependency rule. The
folder tree inside each layer is in that layer's guide (`INDEX.md` lists them). That is the shape the target must reach; you measure the gap against it. (`INIT_TEMPLATE` =
`<MIGRATE_DIR>/../init-project/assets/template`.)

## What to capture (read the target with Glob / Grep / read-only Bash)
1. **Module + stack**: `go.mod` module path, Go version, key deps (gin / pgx / sqlc /
   **common-lib version**). Pin
   `gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2` **exactly**
   (`v2.3.0` is the blueprint). If the pin is missing or below `v2.3.0`, grep for residue:
   `ServiceIdMiddleware`, `ErrorLoggingMiddleware`, `GetServiceId`, `ContextKey_ServiceId`, and the
   legacy error rendering: `GinErrorHandler`, `stderr.New(Validation|ResourceNotFound|BusinessRule|Service|ThirdParty|InternalServer|Authentication|AccessDenied)Error`,
   `NewSubError`, `WithCode(`. Record version + each hit as a convention gap (Migrator rewrites in
   S1). Record the service's **error prefix** (2-3 upper-case letters) if the user / docs name one,
   else raise it as an Open Question for CP1. Any `NewAuthenticationError` / `NewAccessDeniedError`
   hit is an Open Question too (the platform has no 401 / 403 response code).
   `go list ./...` for the package tree.
2. **Current layout + dialect**: top-level dirs and where each layer lives now; name the dialect
   deltas (`app/` vs `cmd/api/`, `internal/adapter/` vs `internal/delivery/http/`, `external/` vs
   `internal/adapters/gateway/`, root `database/postgres/` vs `internal/adapters/repository/postgres/`,
   flat `internal/domain/` vs per-layer `internal/core/domain/{entity,service,repository,event}/`). (Mocks live where `.mockery.yaml`
   routes them: both `pkg/mocks/` and `internal/mocks/` are blueprint-valid; not a dialect delta.)
3. **Features / bounded contexts**: every domain/feature you can identify (package, handler, route
   names); for each, where its domain model, usecase/service, repository, and handler currently sit.
4. **Layers present vs absent / mixed**: is business logic cleanly separated or mixed (DB calls in
   handlers)? Are aggregates encapsulated (private fields + getters) or plain structs? Are driven
   ports **centralized** in `repository/` + `event/` (the blueprint target) or scattered? Is
   `time.Now()` / `uuid.New()` called inside core? Does `pkg/idgen` (if any) yield UUIDv7
   (`uuid.NewV7`)? Which uuid columns default to `gen_random_uuid()` (list them)?
5. **Cross-cutting**: error handling, response envelope, middleware, config loader, logging: where
   each lives, and whether the target already has a `.golangci.yaml` / `.kiro/steering/`.
   **Error bodies across services**: per upstream, does its gateway decode the upstream's error body
   (`errors[]`, `serviceId`, `responseCode`, …) and which error shape does its mockoon stub return?
   Record the upstream's error body version (legacy envelope or v2.3.0) from the user / its API
   docs; unknown → Open Question. This service's own error body change breaks its callers: list
   the known callers, else raise an Open Question.
6. **Rules the repo already has**: S1 replaces the files that hold them, so list every rule now. Read
   `.kiro/steering/*.md`, `AGENTS.md` and `CLAUDE.md` in full. Then look for the last two in every folder of
   `git worktree list`, and read each copy that git does not track there: an ignored `CLAUDE.md` usually
   exists only in the main checkout. Say for each file whether git tracks it (`git ls-files`). Give each rule
   one row in the map, with one verdict:
   - `covered`: a blueprint guide says the same. Name the guide and the section.
   - `conflict`: it contradicts a blueprint guide, the code, or another old rule. Quote both sides. Do not
     settle it and do not stop for it: the user decides at CP1.
   - `keep`: everything else. Name the file it goes to (`migrator.md` § *Steering and the one rule file*).

   A `CLAUDE.md` that git tracks is a `conflict` row of its own, beside the rows for its rules: the blueprint
   keeps that file out of git, and only the user takes it out.

   A target that was migrated before may hold the user's answers already: a rule in `repo-instance.md` that
   names the guide rule it replaces, or an intro of `AGENTS.md` that says the tracked `CLAUDE.md` stays. Such
   a row is `keep`, in the file where it is now, so that nobody is asked twice.
7. **The delta**: per concern: `current path → blueprint path` plus the convention gaps
   (encapsulation, centralized ports, deterministic-by-injection, DTO-at-edge). This is the heart of
   the map.
8. **Boundary check**: if the target has **no Go code** (empty / non-Go dir), STOP: this is a
   greenfield case for the **`init-project`** skill, not a migration. Status: NEEDS_CONTEXT.

## Candidate slices (advisory)
Propose a slice ordering for the Mapper: cross-cutting + install first, then one feature per slice,
composition root last. Flag cross-feature coupling (feature A's repo used by feature B) that forces
ordering.

## Output
Write `target-map.md`; in your report give the path + a compact delta summary (counts: features,
layers to relocate, convention gaps): pointers, not the file's content. Status line per preamble.
