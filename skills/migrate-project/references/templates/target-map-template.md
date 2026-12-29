# Target Map: content spec for `<target>/docs/migration/target-map.md`

The **Analyzer** writes this (read-only role). A precise picture of the target's **current**
structure + the **delta** to the blueprint. Accurate, not exhaustive: the Mapper turns it into
slices. Markdown.

## Shape

```
# Target Map: <service-name>

Module: <go.mod module path>
Go: <version>   Stack: <gin? pgx? sqlc? common-lib v?>
Analyzed: <YYYY-MM-DD or session marker>

## Current layout
<top-level tree to ~3 levels; annotate which layer each dir holds>

## Dialect deltas (current → blueprint)
| Concern | Current | Blueprint |
|---|---|---|
| composition root | <e.g. app/ + cmd/main.go> | cmd/api/ |
| http handlers | <e.g. internal/adapter/handler/<r>/> | internal/delivery/http/handler/<r>/ |
| domain | <e.g. internal/domain/*.go (flat)> | internal/core/domain/ (per layer: entity/ service/ repository/ event/) |
| usecase | <e.g. internal/<feat>/usecase/> | internal/core/usecase/<context>/<op>/ |
| repository | <e.g. internal/<feat>/repository/ + database/postgres/> | internal/adapters/repository/postgres/ |
| gateways | <e.g. external/<sys>/> | internal/adapters/gateway/<sys>/ |
| ports | <e.g. internal/<feat>/ports/> | centralized in internal/core/domain/{repository,event}/ (gateways in integration/<sys>/) |

## Features / bounded contexts
| Feature | Current home(s) | Notes (layers present, coupling) |
|---|---|---|
| <name> | <usecase / repo / handler / domain paths> | <e.g. repo used by another feature> |

## Convention gaps (vs steering)
- [ ] aggregates: <plain structs / public fields> → encapsulate (private + getters + factories), domain.md
- [ ] ports: <feature-local internal/<feat>/ports/ or scattered> → centralize in internal/core/domain/repository/ + event/ (gateways stay integration/<sys>/), domain.md
- [ ] deterministic-by-injection: time.Now()/uuid.New() in core at <file:line> → clock/idgen, structure.md
- [ ] DTO mapping: <returns aggregate raw?> → map at the edge: handler.md
- [ ] common-lib: <pin + residue, or "v2.3.0, new chain"> → v2.3.0 + handler.md chain (no ServiceIdMiddleware / ErrorLoggingMiddleware / GetServiceId; logger.Config.ServiceName required; httpclient on outbound HTTP), migrator.md S1
- [ ] error codes: <GinErrorHandler / legacy stderr constructors at file:line, or "catalog in place"> → ErrorHandler(catalog) + errorcatalog/ with prefix <PFX or "unknown: ask">, BREAKING, domain.md / migrator.md S1
- [ ] UUIDv7: <idgen System() = v4/v7; gen_random_uuid() columns: table.column, …> → idgen NewV7 + uuid_generate_v7 migration, repository.md / migrator.md S1
- [ ] <other gaps>

## Cross-cutting
- error handling: <where> · response envelope: <where> · middleware: <where> · config packages: <each one, e.g. config/ or cmd/<binary>/config/>

## Error bodies across services
| Upstream | Gateway decodes error body? (file:line) | Stub error shape (mockoon file) | Upstream body version |
|---|---|---|---|
| <sys> | <e.g. reads errors[0].code at …:220> | <legacy envelope / v2.3.0 / none> | <legacy / v2.3.0 / unknown: ask> |
Callers of this service (break on the new error body): <list, or "unknown: ask">
- already has .golangci.yaml? <y/n>   .kiro/steering/? <y/n>

## Rules the repo already has
Read: <every rule file, each untracked copy with its folder; "none" when the repo has no rules>
| Rule | From (file:line) | Verdict | Goes to, or what it contradicts |
|---|---|---|---|
| <one rule> | <CLAUDE.md:2, not tracked, main checkout> | keep | <AGENTS.md / repo-instance.md / repo-<topic>.md / its own guide> |
| <one rule> | <AGENTS.md:4> | covered | <guide.md § section> |
| <one rule> | <.kiro/steering/x.md:9> | conflict | <guide.md § section, or code at file:line: "what it says instead"> |

## Candidate slice order (advisory)
- S1 cross-cutting + install · S2..Sn one feature each (state coupling order) · S-last cmd/api

## Boundary
<if the target has no Go code → "greenfield: use the init-project skill, not migrate-project">
```

## Rules
- The **dialect deltas** table and the **convention gaps** checklist are the heart, the Mapper
  derives slices and target placements from them. Fill them concretely (real paths, real `file:line`
  for ambient-call gaps), not generically.
- **Rules the repo already has** holds every rule of every file it says was read. A rule without a row is
  lost in S1.
- Every feature row must name where the feature lives **now**, so the Migrator knows what to relocate.
- Read-only: this artifact records what you found; it never proposes code edits beyond the advisory
  slice order.
