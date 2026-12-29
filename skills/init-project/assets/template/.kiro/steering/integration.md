---
inclusion: fileMatch
fileMatchPattern: ["**/internal/core/domain/integration/**", "**/internal/adapters/gateway/**", "**/internal/adapters/repository/cache/**"]
---

# Driven Ports & Outbound Gateways

The two halves of every outbound dependency:

- **Define the port** in the domain context that consumes it: for an external system that
  is `internal/core/domain/integration/<sys>/gateway.go` (the contract the core requires).
- **Implement it** in `internal/adapters/gateway/<sys>` (external HTTP services) or
  `internal/adapters/repository/cache` (cache): the adapter that speaks to the real system.

The usecase depends on the port interface; the composition root injects the adapter.
Adapters never import each other.

## Driven port: `internal/core/domain/integration/<sys>/gateway.go`

Interface **plus its data contracts** (request/response structs + read-models). No wire
parsing, no business logic: contracts only. The package is the system name (`package <sys>`).
One `gateway.go` per upstream (read-models may move to a sibling
`readmodels.go`, see `domain.md`).

```go
// Package <sys> is the integration context for the <Upstream> system: it holds the
// driven (outbound) port the core requires plus its data contracts. Interfaces + data only.
package <sys>   // e.g. product

type <Upstream>CreateInput struct  { /* exported fields, json tags for the adapter */ }
type <Upstream>CreateResponse struct { /* ... */ }

type <Upstream> interface {
	Create(ctx context.Context, input <Upstream>CreateInput) (*<Upstream>CreateResponse, error)
}
```

Keep ports **narrow**. If only one operation needs a method, prefer a narrow interface
declared at that usecase (see `usecase.md` ISP note) over widening the shared port.

## Gateway adapter: `internal/adapters/gateway/<sys>/http/`

```
adapters/gateway/<sys>/
    http/
        adapter.go        # Config + unexported adapter struct + NewHTTPAdapter → <sys>.<Upstream>
        <operation>.go    # one file per method body (request build → call → map)
        *_dto.go          # upstream wire DTOs + mapping to integration/domain types
        errors.go         # upstream failure → the port's sentinels (declared in integration/<sys>)
```

```go
// Package http implements the <Upstream> port against the live <Upstream> REST API.
package http

import (
	stdhttp "net/http"

	<sys> "{{MODULE_PATH}}/internal/core/domain/integration/<sys>" // the port it implements
	"gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2/httpclient"
)

type Config struct {
	BaseURL   string
	AuthToken string
	Timeout   time.Duration
}

type httpAdapter struct {        // unexported: only the port interface escapes
	client    *stdhttp.Client
	baseURL   string
	authToken string
}

// NewHTTPAdapter returns the port interface, not the concrete adapter.
// WrapTransport forwards x-correlation-id and x-request-id from context on every
// outbound call: build requests with http.NewRequestWithContext(ctx, ...).
func NewHTTPAdapter(cfg Config) <sys>.<Upstream> {
	timeout := cfg.Timeout
	if timeout <= 0 {
		timeout = defaultTimeout
	}
	return &httpAdapter{
		client: &stdhttp.Client{
			Timeout:   timeout,
			Transport: httpclient.WrapTransport(nil),
		},
		baseURL:   cfg.BaseURL,
		authToken: cfg.AuthToken,
	}
}
```

Method bodies (in `<operation>.go`):
1. Build the upstream request from the port input with `http.NewRequestWithContext(ctx, …)`
   so `httpclient` can forward correlation/request ids.
2. Call; cap the response body (`io.LimitReader`, e.g. `1<<20`).
3. Decode the upstream DTO, **map it to the `integration/<sys>` type**: never leak the wire DTO outward.
4. Translate failures into the **integration port's sentinels or typed errors**
   (`integration/<sys>/gateway.go`), never catalog-coded errors (`errors.md`):
   not-found the caller treats as empty → `(nil, nil)` or a port sentinel;
   transport / 5xx / malformed → wrap the cause in the port's unavailable sentinel;
   timeout → the port's timeout sentinel. The **usecase** maps these to domain constructors,
   choosing the dependency's `005` / `006` code or a business code at the decision point,
   and logs with `logger.Err(err, logger.CategoryExternal|Timeout|Network)`.
   An adapter that needs the upstream's specific failure decodes the error body **that upstream**
   answers: a common-lib v2.3.0 upstream answers `{ responseCode, errorCode, errorMessage }`
   (branch on `responseCode` for the class, `errorCode` for the condition, never the legacy
   `errors[0].code`); a legacy upstream still answers its old envelope. When an upstream switches,
   change its error DTO, the adapter tests and its stub (`e2e.md`) in the same change.

## Cache adapter: `internal/adapters/repository/cache`

The `Cache` port lives in the centralized `repository` package , 
`internal/core/domain/repository/cache.go` (`repository.Cache`). Same adapter shape: the constructor
returns that port. It takes the `go-redis` client that `cmd/api` opens with
`internal/adapters/repository/redis`, so it does not import that adapter.

```go
import "{{MODULE_PATH}}/internal/core/domain/repository"

func NewCache(client *redis.Client) repository.Cache { /* ... */ }
```

## Test doubles

Do not write a fake of the port by hand. Unit tests use its mockery mock (`make mock-gen`,
`testing.md`), and e2e keeps the real adapter and points its `base_url` at the upstream's stub
(`e2e.md`).

## Don'ts

- ✗ Business logic in an adapter: only protocol + mapping + error translation.
- ✗ Returning the concrete struct from the constructor: return the port (`<sys>.<Upstream>`).
- ✗ Leaking upstream wire DTOs past the adapter boundary.
- ✗ Importing a usecase, a handler, or another adapter.
