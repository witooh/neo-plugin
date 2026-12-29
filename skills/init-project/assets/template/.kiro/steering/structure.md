---
inclusion: always
---

# Project Structure: Hexagonal / DDD Go Service

Where code goes, which rules hold, and how to finish. The layer guides (`INDEX.md`) carry the code
skeletons.

## Working principles

- **Ask when the requirement leaves architecture or a name open.** A wrong guess there spreads into
  every layer. If nobody can answer, take the option these guides support, stay inside the confirmed
  scope, and write the decision in your result. Stop when the work would go beyond that scope.
- **Do what was asked, then list the rest.** Report other problems at the end of your result instead
  of fixing them, so the diff stays reviewable. Delete only the code that your own change made dead.
- **Say what you did not check.** The reader acts on your result, so name every check you skipped or
  could not run.

## Placeholders

The guides use a neutral `Order` domain and these placeholders. The real names of this service are in
`repo-instance.md`, the only guide a new service rewrites. The other guides stay generic.

| Placeholder | Meaning | Example |
|---|---|---|
| `{{MODULE_PATH}}` | the `module` line in `go.mod` | `example.com/org/<service>` |
| `{{SERVICE_NAME}}` | short service name | `<service>` |
| `<context>` | bounded context, always lowercase: the folder under `usecase/` and `handler/` | `order` |
| `<Aggregate>` | an aggregate or entity | `Order` |
| `<Upstream>` / `<sys>` | an external system and its package | `Payment` / `payment` |
| `<operation>` / `<Op>` | a usecase package in snake_case, and its PascalCase name | `cancel_order` / `CancelOrder` |

## Layers

| Layer | Path | Does | May import (this repo, common-lib) |
|---|---|---|---|
| Domain | `internal/core/domain/**` | business rules, aggregates, coded errors, driven ports | common-lib `stderr` only |
| Usecase | `internal/core/usecase/**` | one operation: its flow | domain, helpers such as `pkg/clock`, common-lib `stderr` and `logger` |
| Delivery | `internal/delivery/**` | HTTP and Kafka input, turned into usecase calls | usecase, domain, `pkg`, common-lib |
| Adapters | `internal/adapters/**` | implement a driven port against a real system, with its transaction | domain, `pkg`, common-lib |
| Composition root | `cmd/api/**` | build and wire everything | everything |
| Config | `config/**` | typed config, read once at startup | an adapter's `Config` type, common-lib |
| Shared libraries | `pkg/**` | technical helpers with no business meaning | `pkg`, common-lib |

A new service does not show these placements yet:

- `core/domain` is split by technical layer, not by context: `entity/`, `service/`, `repository/`,
  `event/`, and `enums.go` + `errors.go` at its root. Imports inside it go one way: root ← `entity` ←
  {`repository`, `event`} ← `service`.
- Driven ports sit together in `domain/repository` (persistence, cache, number generators) and
  `domain/event` (event bus), one interface per file. The exception is an external system: its port
  is `domain/integration/<sys>/gateway.go`.
- A usecase is `core/usecase/<context>/<operation>/`, with `usecase.go` and `exec.go`.
- Kafka wire contracts (event ids, Avro models, schemas) live in `pkg/messaging`, because delivery and
  adapters both need them and may not import each other.
- Generated code is `adapters/repository/postgres/sqlc/`, `internal/mocks/` and `pkg/mocks/`.
- Update `repo-instance.md` before you add a context under `internal/` or move a layer.
- Never commit `vendor/` or secrets (`.env*`, keys, `credentials*`).

## The dependency rule and the other invariants

Imports point inward only: `delivery / adapters → usecase → domain`. An interface lives in the inner
layer that uses it, and its implementation lives outside. If an inner layer seems to need an outer
one, the design is wrong, so rethink it before you write code.

### Rules the linter checks

golangci-lint fails on a violation in a line you changed, in the pre-push hook and in the CI `lint` job.
Moving a file changes no line, so lint the whole repo after a move (`tooling.md`).

- **No import crosses a layer outward.** This includes delivery and adapters importing each other.
- **`domain` and `usecase` stay free of frameworks:** no `gin`, `net/http`, `database/sql`, `pgx`,
  `go-redis` or `kafka-go`, and nothing that wraps them: `pkg/cache`, `pkg/lib/kafka`, or common-lib
  `httpclient`, `middleware` and `stdresp`. They do not import `config` or `pkg/messaging` either.
- **`domain` takes only `stderr` from common-lib, so it never logs.** It returns errors, and the usecase
  logs them. It does not import `pkg/clock` or `pkg/idgen` either: it takes the value.
- **`domain` and `usecase` are deterministic-by-injection:** they never read the clock (`time.Now`,
  `time.Since`, `time.Until`), create a random or time-based uuid, or use `rand` or `os.Getenv`, so a
  test can fix the time, the ids and the input.
- **`pkg` imports nothing from `internal` or `config`.**
- **`logger.Fatal` and `logger.Panic` stay in `cmd`.**
- **Errors are handled:** none is ignored, with or without `_ =`, except from Close, Flush, print,
  `os.Remove`, `os.Setenv`, `rand.Read`, a hash or in-memory write and the calls `.golangci.yaml` lists. Use
  `errors.Is` / `errors.As`, not `==` or a type assertion.
- **A `//nolint` names its linter and says why:** `//nolint:errcheck // <reason>`. One that hides nothing
  fails too, and so does `//lint:ignore`, `//exhaustive:ignore` or a `//nolint` of `nolintlint`.
- **Tests stay switched on:** no `t.Skip` unless the test needs Docker, no assertion that is always true, no
  commented-out code.

### Rules only a review catches

- **A usecase never imports another usecase, an adapter another adapter, or a handler another
  handler.** Declare a narrow port in `domain/repository` or `domain/event` for what you need, let an
  adapter satisfy it, and wire it in `cmd/api`. Only `delivery/http/router` and `cmd/api` import the
  handlers, and only `cmd/api` imports concrete adapters.
- **One operation is one usecase package and one handler file.** New behaviour is a new package, not
  another method on a shared service.
- **Aggregates have private fields, getters and intent-named commands, never setters.** They hold
  persisted state only. A value resolved during the operation is a usecase return value.
- **Map at the edges.** HTTP, SQL and Kafka DTOs never cross a layer, and neither does a raw aggregate
  on the wire.
- **Change the source of generated code and regenerate it**, because the next `make gen` deletes hand
  edits.
- **A test file mirrors its source file** and tests the exported API (`testing.md`).
- **Fix the code that the linter or a test reports, never silence the report.** `//nolint` is only for a
  false alarm that you can explain, on the one line it is about, never on a function or a file. Do not
  loosen `.golangci.yaml`, a script or an assertion. If the rule or the test looks wrong, stop and ask.
- **Comments go on function and type headers, never inside a function body.** Rename or extract instead.
  Only a `//nolint` with its reason may stand on a line of code. Do not copy a sample's comments.
- **A refactor that keeps behaviour is proven by the existing tests**, unchanged and green.

### Ambient capabilities

The clock and new ids are technical primitives that every layer needs in the same way, so they are not
driven ports. They live in `pkg/clock` and `pkg/idgen` (UUIDv7), each with a `System()` implementation
wired in `cmd/api` and a stub in its `*test` package. The usecase holds the injected `clock.Clock` or
`idgen.Generator`. A domain service takes the value (`now time.Time`), never the clock.

## When a pattern isn't in the steering

If no guide shows the layout or the case in front of you, or you would have to bend a rule, stop before
you write code. Show the user the case and ask how to handle it. If nobody can answer, report it as
blocked. Then add the decision to `repo-instance.md` as part of the same work, because a pattern that
lives only in code gets copied without its reason.

## Logging and errors

Error codes, their HTTP status and who raises them are in `errors.md`. Logging uses common-lib `logger`:

- Scope with `l := logger.Context(ctx)`, which adds `correlationId` and `requestId`. Package-level
  `logger.Info` is for process events in `cmd/api`.
- Messages are event names: `<context>.<operation>.started|succeeded|failed`.
- Levels: `debug` for steps, `info` for a business event that succeeded, `warn` when something odd
  happened but the operation completed, or the caller caused the failure (a 4xx), `error` for any other
  failure. `Fatal` and `Panic` are for startup only.
- Pair a failure with `logger.Err(err, logger.Category…)`: `Database`, `Cache`, `Message`, `Validation`,
  `Data`, `Network`, `Configuration`, `Authentication`, `Authorization`, `Resource`, `Business`, `External`,
  `Rate` or `Timeout`. Without one the log says `UNKNOWN`. A coded error shows its code in the message, not
  in a field of its own. Add `logger.DBFields`, `CacheFields` or `KafkaFields` when you have their values.
- `LoggingMiddleware` logs HTTP requests, so a handler does not: a failed one, even a 4xx, at `error`, a
  successful one at `debug`, which the default level `info` hides. The library does not redact or truncate;
  Fluentbit does.

## Before you call it done

While you work, test only the packages you changed, once. At the end, run this set once. When a check
fails, fix the cause and rerun that check.

```bash
gofmt -l ./internal ./cmd ./config ./pkg
go build ./... && go vet ./...
scripts/lint.sh
make test
```

`make test` needs Docker. CI runs the tests with `-short`, which skips the Docker-backed ones, so this
run is the only one that covers them. CI also fails below 80% coverage, and `make test-cover` shows the
number when you added code with few tests. CI runs the whole e2e suite on every merge request, so locally run
only the specs that cover a risky change (`e2e.md`).
