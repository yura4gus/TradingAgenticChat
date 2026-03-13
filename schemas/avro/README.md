# Avro Data Contracts

These schemas define the event contract between backend runtime producers and
the analytics pipeline (Kafka -> Spark -> Iceberg).

## Scope

- Canonical event contracts for chat runtime and cost telemetry.
- Backward-compatible schema evolution only.
- Producer payload must validate against these schemas before publish.

## Versioning policy

- Subject naming: `<domain>.<event>.v1`.
- Compatibility mode: `BACKWARD`.
- Allowed in minor evolution:
  - add nullable field with default,
  - add field with explicit default,
  - add optional enum value only after consumer readiness.
- Not allowed:
  - remove required fields,
  - change field type incompatibly,
  - reuse field name with different semantics.

## Initial subjects

- `chat.message.created.v1`
- `chat.request.state_changed.v1`
- `chat.request.recorded.v1`
- `chat.llm.transaction.v1`

## Runtime notes

- UUIDs are serialized as strings.
- JSON blobs are serialized as string fields (`*_json`) for strict Avro typing.
- `occurred_at` uses Avro logical type `timestamp-millis`.
