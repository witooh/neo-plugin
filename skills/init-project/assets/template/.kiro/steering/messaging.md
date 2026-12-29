---
inclusion: fileMatch
fileMatchPattern: ["**/internal/delivery/consumer/**", "**/internal/adapters/eventbus/**", "**/pkg/messaging/**"]
---

# Messaging (Kafka inbound + outbound)

Two directions, plus a shared contract:

- **Inbound**: `internal/delivery/consumer`: receive events, route them to usecases.
- **Outbound**: `internal/adapters/eventbus`: publish domain events (implements the
  `event.EventPublisher` port in `internal/core/domain/event`).
- **Infra**: `internal/adapters/eventbus/kafka`: shared client glue (producer/consumer), over the generic
  client in `pkg/lib/kafka`. The processor takes `kafka.KafkaMessage` from `pkg/lib/kafka`, because delivery
  may not import an adapter.
- **Contract**: `pkg/messaging`: the wire contract both directions share, `eventid`
  (routing ids), `models` (Avro transport models), `schema` (`.avsc`). It lives in `pkg/`
  so inbound (delivery) and outbound (adapter) both import it without crossing layers.

```
internal/delivery/consumer/
    processor.go         # owns an inbound port + routes by event id → usecase.Exec
internal/adapters/eventbus/
    eventbus.go          # ProducerAdapter / ConsumerAdapter + New…Adapter (over the kafka producer/consumer)
    kafka/
        producer/        # low-level produce
        consumer/        # low-level consume loop
pkg/messaging/           # wire contract shared by inbound + outbound (imported by both, crosses no layer)
    eventid/             # ProcessingTopic / SuccessTopic enums + routing ids
    models/              # Avro / transport models (generated; regen from schema/)
    schema/              # .avsc schema definitions (regen source)
```

## Inbound: processor (driving adapter)

The processor is a **driving adapter**: it owns a small inbound port (the usecase
contract it needs), decodes the transport payload into a local DTO, and dispatches by
event id. It does **not** import the usecase package: it depends on the port
structurally, so any matching `Exec` satisfies it.

```go
// Package consumer routes inbound events to usecases. Transport DTOs only; no business logic.
package consumer

// <Thing>Upserter is the driving port into the <thing> use case (satisfied structurally).
type <Thing>Upserter interface {
	Exec(ctx context.Context, /* domain inputs */) error
}

type processor struct {
	<Thing>s <Thing>Upserter
}

func New(u <Thing>Upserter) *processor { return &processor{<Thing>s: u} }

func (p *processor) Process(ctx context.Context, msg *kafka.KafkaMessage[models.<Event>]) error {
	l := logger.Context(ctx)
	switch eventid.ProcessingTopic(msg.Data.EventID) {
	case eventid.ProcessingTopic_<Case>:
		return p.handle<Case>(ctx, msg.Data.Data)
	default:
		l.Debug("kafka.event.ignored", logger.String("eventId", msg.Data.EventID))
		return nil
	}
}

func (p *processor) handle<Case>(ctx context.Context, data []byte) error {
	var dto <Case>Data
	if err := json.Unmarshal(data, &dto); err != nil {
		invalid := domain.NewInvalidFieldFormatError("data", err.Error())
		logger.Context(ctx).Warn("kafka.event.process.failed", logger.Err(invalid, logger.CategoryMessage))
		return invalid
	}
	return p.<Thing>s.Exec(ctx, /* ... */)
}
```

The usecase logs its own failure (`usecase.md`), so the processor logs only what it rejects itself.

Write one `case` for every id in the `eventid` enum: `exhaustive` reports a missing one even when there is a
`default`. The `default` is for an id that the enum does not know.

> When a usecase method that the processor calls is renamed, the **processor's own port
> method and the call site must change in the same commit**: the structural match
> breaks the instant the names diverge.

### Transport DTOs

Structs mirroring the upstream event payload (with `json`/Avro tags) live in the
consumer (or `pkg/messaging/models`). Map them to domain inputs before calling the
usecase; never pass a transport DTO into `domain`.

## Outbound: publisher

Satisfies the `event.EventPublisher` port structurally: the usecase depends on the port
(in `internal/core/domain/event`); the composition root injects this adapter. Unlike the
gateway/repository constructors that return their port interface, the producer constructor
returns its concrete adapter type (`ProducerAdapter`) and an error:

```go
func NewProducerAdapter(ctx context.Context, cfg *producer.Config) (ProducerAdapter, error) { /* ... */ }
```

Publish **domain events** (from the `event` package's `events.go`, e.g.
`event.<Aggregate>Opened`) mapped to the wire model. Keep the published contract stable, it is
an API.

## Semantics

- **At-least-once.** `Process` must be **idempotent**: the same event may be delivered
  twice. Dedupe by a natural key or an idempotency check in the usecase.
- **An error from `Process` does not make Kafka deliver the event again.** The reader has already
  moved on, and a commit covers every earlier offset of its partition. If the loop only logs the error
  and takes the next event, the next commit loses the failed one. So the consume loop finishes each
  event before it takes the next:
  - `Process` returned `nil`: commit. Return `nil` for an event this service does not handle, too.
  - The error may pass (database down, upstream timeout): wait, then process the same event again.
  - The error cannot pass (a bad payload), or the retries ran out: store the event and the reason in a
    dead letter, then commit. `Consume` in `pkg/lib/kafka` closes its channel when `Unmarshal` fails, so let
    `models.<Event>` keep a payload it cannot decode, and reject it in `Process`.
  - The dead letter cannot be stored: do not commit. Try again, or stop the process with an error, so
    that it restarts and reads again from the last committed offset.
  - The service is shutting down: leave the unfinished event uncommitted.
- Log with `logger.Context(ctx)`, event-name messages, and `logger.Err(err, logger.CategoryMessage)`
 : add `logger.KafkaFields(topic, partition, offset, elapsed)` when those values are in
  hand (`structure.md` § *Logging and errors*). Never `Fatal`/`Panic` in `Process`.
- `eventid` enums are the single source of routing truth: add a case there + in `Process`.

## Don'ts

- ✗ Business logic in the processor: decode, route, delegate.
- ✗ Importing the usecase package into the consumer (depend on the inbound port instead).
- ✗ Failing the whole batch on an unknown event id: skip it.
