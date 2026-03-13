# Data Contracts Avro Plan

Date: 2026-03-13
Scope: unified event contracts for Kafka -> Spark -> Iceberg

## Why this exists

- Postgres v2 tables are transactional source-of-truth (OLTP).
- Analytics and batch/stream layers need stable contracts independent of OLTP schema churn.
- Avro contracts unify producers and consumers with compatibility checks.

## Contract set (v1)

- `schemas/avro/chat.message.created.v1.avsc`
- `schemas/avro/chat.request.state_changed.v1.avsc`
- `schemas/avro/chat.request.recorded.v1.avsc`
- `schemas/avro/chat.llm.transaction.v1.avsc`

## Platform target topology

- Producer (backend runtime) -> Kafka topic (Avro payload)
- Schema Registry enforces compatibility per subject
- Spark streaming/batch reads Avro schema-id payloads
- Iceberg tables store normalized analytics rows

## Subject and topic mapping (initial)

- Subject: `chat.message.created.v1` -> Topic: `chat.events.message.created`
- Subject: `chat.request.state_changed.v1` -> Topic: `chat.events.request.state_changed`
- Subject: `chat.request.recorded.v1` -> Topic: `chat.events.request.recorded`
- Subject: `chat.llm.transaction.v1` -> Topic: `chat.events.llm.transaction`

## Compatibility and evolution rules

- Registry mode: `BACKWARD`.
- Required for every PR changing `.avsc`:
  - schema diff review,
  - compatibility check against latest registered version,
  - consumer impact note.
- Allowed changes:
  - add field with default,
  - add nullable field with default `null`.
- Disallowed changes:
  - remove required fields,
  - incompatible type changes,
  - semantic repurposing of existing fields.

## Implementation steps

1. Add producer serializer abstraction (`AvroEventPublisher`).
2. Publish v1 events from current persistence hooks.
3. Add CI contract checks for `.avsc` JSON validity and naming.
4. Add Schema Registry integration test in CI/staging.
5. Add Spark ingestion jobs and Iceberg table DDL mapped to v1 schemas.
6. Add data quality monitors (null-rate, lag, late-arrival).

## Done now

- Avro contract directory bootstrapped under `schemas/avro/`.
- Initial v1 schemas created for message, request-state, request-record, llm-transaction.

## Not done yet

- Runtime publisher wiring to Kafka.
- Registry registration pipeline.
- Spark/Iceberg ingestion code and operational monitors.
