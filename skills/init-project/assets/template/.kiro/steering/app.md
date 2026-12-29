---
inclusion: fileMatch
fileMatchPattern: ["**/cmd/**", "**/config/**"]
---

# Composition Root and Configuration

## `cmd/<binary>`

Wiring only: no business rule, no DTO. Each binary is its own composition root.

| File | Does |
|---|---|
| `main.go` | load the config, set up the logger, call `Run`. It alone may end the process |
| `app.go` | `Run`: open the connections, build the parts, start the servers |
| `adapters.go` | build the gateways, publishers and generators |
| `http.go` | build the usecases and handlers, run the HTTP server |
| `consumer.go` | wire the processor to the consume loop (`messaging.md`) |

- Functions that build usecases take ports, never concrete adapters.
- When an integration package has the name of a handler, import it as `dm<sys>`.
- `Run` checks the error catalog before it opens a connection. A failure at startup is returned, not hidden.
- On shutdown the process waits for the requests and the event in progress. The HTTP server and the consumer in one
  process share one `ctx`.

## Config

- One typed `Config`, loaded once at startup. No global, and no usecase or adapter reads the config by itself.
- Every new key goes into the committed `config.yaml` too, even when it is empty. An environment variable can only
  replace a key that is there.
- A secret comes from the environment or the secret store, never from a committed file.
- `logger.service_name` holds the service id, the same as `service.service_id`.
