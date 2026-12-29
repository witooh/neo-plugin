---
inclusion: fileMatch
fileMatchPattern: ["**/internal/core/domain/integration/**", "**/internal/adapters/gateway/**", "**/internal/adapters/repository/cache/**"]
---

# External Systems and Cache

The core declares the port it needs, and an adapter speaks to the real system.

## Port

- `internal/core/domain/integration/<sys>/gateway.go` has the interface, its data types and its failure values. No
  JSON tag, wire format or business rule.
- Keep it narrow: only what a usecase of this service calls.

## Gateway

- It lives in `internal/adapters/gateway/<sys>/http/`, one file per operation. `NewHTTPAdapter(Config)` returns the
  port, never the struct.
- It only builds the request, calls, maps the answer and translates the failure. Wire types stay inside it, in
  `*_dto.go`.
- Every call uses the caller's `ctx` and common-lib's `httpclient` transport, so that the correlation id goes along.
- Every client has a timeout, and every response body has a size limit.
- Every field of `Config` has a `mapstructure` tag. Without one the value stays empty and nothing fails.

### Which failure is which

| What happened | The port's failure |
|---|---|
| the upstream says it does not exist | a not-found sentinel, or `(nil, nil)` when the caller treats it as empty |
| connection refused, or `responseCode` `005` | unavailable: it was not processed |
| timeout, or `responseCode` `006` | timeout: the outcome is unknown |
| any other transport failure, a 5xx or an unreadable answer | for a read: unavailable. For a write: timeout, because the upstream may have done it |

- Keep the cause in the failure. The usecase gives it a code (`errors.md`).
- Read the error body that this upstream really sends. When it changes, change the adapter, its tests and its stub
  together.

## Cache

- The port is `repository.Cache`, in `internal/core/domain/repository/cache.go`. The template still declares it in the
  adapter: move it in the change that first uses it.
- A missing key is `(nil, nil)`. A failure goes up as it is, never through `NewDBError`.
- The usecase logs a cache failure and goes on without the cache, or returns the cache's own `8xxx` code.
