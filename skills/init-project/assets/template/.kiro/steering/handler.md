---
inclusion: fileMatch
fileMatchPattern: "**/internal/delivery/http/**"
---

# HTTP Delivery Layer

Turns an HTTP request into one usecase call and its result into a response. No business rule, repository call or
upstream call here.

## Handlers

- `handler/<resource>/handler.go` has only the `Handler` struct and `New`. Each endpoint is a method in its own file,
  `<operation>.go`.
- The struct has one usecase interface per endpoint, with the suffix `UC` (`GetUC`), because a field may not have
  the name of a method.
- An endpoint binds the request, maps it to domain values, calls `Exec`, and maps the result. On a failure it calls
  `c.Error(err)` and returns (`errors.md`).
- Pass `c.Request.Context()` to `Exec`, never `c`: with `c` the correlation id can get lost.
- A success answers `stdresp.StandardResponse`, with `logger.ServiceName()` as the service id.
- `handler/shared/` holds `HandleValidationError`, which wraps `stdresp.FromBind`. Add it with the first handler.

## DTOs

- The request and the response of a resource, with their mappers, are in `dto/<resource>.go`. The names start with
  the resource: `OrderCreateRequest`, `OrderResponse`.
- A field has a plain wire type: string, bool or number. Never a `decimal.Decimal`, a `uuid.UUID` or a domain
  enum.
- The request's mapper parses into domain values and returns a coded validation error. The response's mapper reads
  through getters.
- An aggregate or a port's read-model never goes out as it is.

## Middleware

Use common-lib's middleware, never a copy. The order is fixed: correlation id → request id → request audit, when the
service has it → logging → error handler → recovery. In any other order a panic is not logged or not answered as
JSON.

## Router

- Each resource registers its routes in its own `router/<resource>.go`, and `router.New` creates the groups.
- The router is the only package here that imports the handlers.
- `/health` answers without calling a dependency.
- A request with an unknown JSON field is rejected.
