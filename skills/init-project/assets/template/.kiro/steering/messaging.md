---
inclusion: fileMatch
fileMatchPattern: ["**/internal/delivery/consumer/**", "**/internal/adapters/eventbus/**", "**/pkg/messaging/**"]
---

# Messaging (Kafka)

Inbound events come in through `internal/delivery/consumer/`, outbound events go out through
`internal/adapters/eventbus/`, and both use the wire contract in `pkg/messaging/`.

## Wire contract

- A published event is an API for other services. Do not rename or remove a field or an event id without them.
- `pkg/messaging/eventid` is the only source of routing ids.
- A transport model never goes into the core. Map it at the edge.

## Processor

- It decodes, picks the handler by event id, maps the payload to domain values and calls the usecase. No business
  rule.
- It declares the small port it needs and does not import the usecase package. `cmd` passes the usecase in.
- Every id in `eventid` has its own `case`. An event with any other id is not for this service: skip it.
- A payload that does not decode is an error, never a skipped event.

## Consume loop

- **Delivery is at least once.** Processing the same event twice must give the same result.
- **The loop finishes one event before it takes the next**, because a commit covers every earlier offset of the
  partition. It decides like this:

| Result | Then |
|---|---|
| processed, or not for this service | commit |
| a failure that may pass, such as a database that is down | wait, then process the same event again; `structure.md` says when an upstream write may be sent again |
| a failure that cannot pass, or no retries left | store the event and the reason in a dead letter, then commit |
| the dead letter cannot be stored | do not commit: try again, or stop the process with an error |
| the service is shutting down | do not commit the unfinished event |

- An event that cannot be decoded at all goes to the dead letter too. It must not end the loop or be committed as
  unknown.
- The loop puts the correlation id of the message, or a new one, into `ctx` before it processes the event.
- A log line about an event has its topic, partition and offset.

## Publisher

- It implements the event port of the domain and maps the domain event to the wire contract.
- Publish after the transaction has committed, never inside it.
- The usecase decides what a failed publish means (`errors.md`).
