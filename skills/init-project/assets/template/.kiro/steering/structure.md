---
inclusion: always
---

# Structure and Rules

A hexagonal / DDD Go service: its layers, where code goes, the rules that hold in every layer, and how to
finish. The rules of one layer are in its own guide (`INDEX.md`).

## Working principles

- **Ask when the requirement leaves architecture or a name open.** A wrong guess there spreads into every
  layer. If nobody can answer, take the option these guides support, stay inside the confirmed scope, and
  write the decision in your result.
- **Do what was asked, then list the rest.** Report other problems instead of fixing them. Delete only the
  code that your own change made dead.
- **Say what you did not check.** Name every check you skipped or could not run.

## When a pattern isn't in the steering

If no guide covers the case, or you would have to bend a rule, stop before you write code and ask. If nobody
can answer, report it as blocked. Write the decision in `repo-instance.md` in the same change, because a
pattern that lives only in code gets copied without its reason.

## Names in these guides

| Placeholder | Meaning |
|---|---|
| `{{MODULE_PATH}}` | the `module` line in `go.mod` |
| `<PREFIX>` | the error code prefix of this service |
| `<context>` | a bounded context, always lowercase, such as `order` |
| `<resource>` | what a group of endpoints is about, such as `order` |
| `<Aggregate>` | an aggregate or entity, such as `Order` |
| `<operation>` / `<Op>` | a usecase package in snake_case, and its PascalCase name: `cancel_order` / `CancelOrder` |
| `<sys>` | an external system, such as `payment` |
| `<binary>` | one program of this service, such as `api` |

`repo-instance.md` has the real names.

## Layers

| Layer | Path | Does | May import |
|---|---|---|---|
| Domain | `internal/core/domain/` | business rules, aggregates, error codes, ports | common-lib `stderr` only |
| Usecase | `internal/core/usecase/` | the flow of one operation | domain, helpers such as `pkg/clock`, common-lib `stderr` and `logger` |
| Delivery | `internal/delivery/` | turns HTTP and Kafka input into usecase calls | usecase, domain, `pkg`, common-lib |
| Adapters | `internal/adapters/` | implement a port against a real system | domain, `pkg`, common-lib |
| Composition root | `cmd/<binary>/` | builds and wires everything | everything |
| Config | `config/`, or `cmd/<binary>/config/` when each binary has its own | typed config | an adapter's `Config` type, common-lib |
| Shared libraries | `pkg/` | technical helpers with no business meaning | `pkg`, common-lib |

## Where things go

| What you add | Where |
|---|---|
| aggregate, value object, computed result, read-model | `internal/core/domain/entity/` |
| business rule that no single aggregate owns | `internal/core/domain/service/` |
| port for persistence, cache or a number generator | `internal/core/domain/repository/` |
| domain event, port to the event bus | `internal/core/domain/event/` |
| port to an external system, with its data types and failure values | `internal/core/domain/integration/<sys>/` |
| typed constants, error codes with their constructors | `enums.go` and `errors*.go` at the root of `internal/core/domain/` |
| one operation | `internal/core/usecase/<context>/<operation>/` |
| one endpoint | `handler/<resource>/<operation>.go`, `dto/<resource>.go` and `router/<resource>.go` in `internal/delivery/http/` |
| Kafka input | `internal/delivery/consumer/` |
| implementation of a port | `internal/adapters/`: `repository/postgres/`, `repository/cache/`, `gateway/<sys>/http/` or `eventbus/` |
| Kafka wire contract: event ids, transport models, schemas | `pkg/messaging/`, because delivery and adapters both need it and may not import each other |

- `core/domain` is split by kind, not by context. Imports inside it go one way: root ← `entity` ←
  {`repository`, `event`} ← `service`.
- Add a new context to `repo-instance.md` in the same change.
- Generated code is `sqlc/`, `internal/mocks/` and `pkg/mocks/`. Change its source and regenerate it, because
  the next `make gen` deletes hand edits.
- Never commit `vendor/` or a secret (`.env`, keys, `credentials*`).

## The rules

### Checked by lint

`.golangci.yaml` and `scripts/lint.sh` have the exact form, and each message says what to do instead. They
report only lines you changed, so `tooling.md` says when to lint the whole repo.

- Imports point inward only: `delivery / adapters → usecase → domain`. Delivery and adapters do not import
  each other.
- `domain` and `usecase` use no web, SQL, cache or Kafka library, no package that wraps one, and neither
  `config` nor `pkg/messaging`.
- `domain` never logs.
- `domain` and `usecase` never read the clock, make a new id, use `rand` or read the environment.
- `pkg` imports nothing from `internal` or `config`.
- `logger.Fatal` and `logger.Panic` stay in `cmd`.
- No error is dropped, not even with `_ =`. Test an error with `errors.Is` or `errors.As`.
- No commented-out code, and no test that cannot fail.
- A `//nolint` names its linter and its reason. No other ignore comment is allowed.

### Checked by review

- **A usecase never imports another usecase, an adapter another adapter, or a handler another handler.**
  Declare a narrow port in `domain` for what you need, and wire it in `cmd`.
- **An interface lives in the inner layer that uses it.** If an inner layer seems to need an outer one, the
  design is wrong.
- **Only `cmd` builds adapters and usecases.** Only `delivery/http/router` and `cmd` import the handlers.
- **One operation is one usecase package and one handler file.** New behaviour is a new package, not another
  method.
- **Map at the edges.** An HTTP, SQL or Kafka type never crosses a layer, and an aggregate never goes on the
  wire as it is.
- **Fix the code that lint or a test reports, never silence the report.** `//nolint` is only for a false alarm,
  on the one line it is about. Do not loosen `.golangci.yaml`, a script or an assertion. If the rule or the
  test looks wrong, stop and ask.
- **Comments go on function and type headers, never inside a function body.** Rename or extract instead. Only a
  `//nolint` with its reason may stand on a line of code.
- **A refactor that keeps behaviour is proven by the existing tests**, unchanged and green.

### Ambient capabilities

The clock and new ids are not ports. They come from `pkg/clock` and `pkg/idgen` (UUIDv7), and `cmd` injects
their `System()` form. A usecase holds the `Clock` or `Generator`. A domain service takes the value, such as
`now time.Time`.

## Who owns what

| What | Owner |
|---|---|
| transaction | the repository method (`repository.md`). A usecase never opens one |
| error code | the usecase, through a domain constructor (`errors.md`) |
| HTTP status and error body | common-lib, from the code |
| log line of a failure | the usecase, once. The domain and the adapters return the failure without logging it. A consumer logs what it rejects itself |
| log line of an HTTP request | `LoggingMiddleware`. A handler logs neither the request nor the failure |
| retry of an event | the consume loop (`messaging.md`) |
| retry of an upstream call | the gateway, and only for a read. A write whose outcome is unknown is sent again only when sending it twice gives the same result as once |
| config values | `cmd`, which passes each part its own values (`app.md`) |

## Logging and errors

- Log through `logger.Context(ctx)`, so that the line has the correlation id. The package-level logger is for
  process events in `cmd`.
- The message is an event name: `<context>.<operation>.started`, `.succeeded` or `.failed`.
- Levels: `debug` for a step, `info` for a business event that succeeded, `warn` when the caller caused the
  failure (a 4xx) or the operation still completed, `error` for any other failure.
- A failure line has `logger.Err(err, logger.Category…)` with the category of its cause.
- Codes, and who maps what, are in `errors.md`.

## Before you call it done

While you work, test only the packages you changed, once. At the end, run this set once. When a check
fails, fix the cause and rerun that check.

```bash
gofmt -l $(git ls-files -co --exclude-standard '*.go')
go build ./... && go vet ./...
scripts/lint.sh
make test
```

`make test` needs Docker, and it is the only run that covers the Docker-backed tests: CI skips them. CI also
fails below 80% coverage (`make test-cover`). `e2e.md` says when to run e2e locally.
