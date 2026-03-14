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

## Runtime env config

- `AVRO_PUBLISHER_ENABLED` (`true|false`)
- `AVRO_PUBLISHER_BACKEND` (`stdout|kafka`)
- `AVRO_SCHEMA_DIR` (default: `schemas/avro`)
- `KAFKA_BOOTSTRAP_SERVERS`
- `KAFKA_CLIENT_ID`
- `SCHEMA_REGISTRY_URL`
- `AVRO_TOPIC_CHAT_MESSAGE_CREATED`
- `AVRO_TOPIC_CHAT_REQUEST_STATE_CHANGED`
- `AVRO_TOPIC_CHAT_REQUEST_RECORDED`
- `AVRO_TOPIC_CHAT_LLM_TRANSACTION`

Security and reliability settings:

- `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM`
- `KAFKA_SASL_USERNAME`, `KAFKA_SASL_PASSWORD`
- `KAFKA_SSL_CA_LOCATION`, `KAFKA_SSL_CERTIFICATE_LOCATION`
- `KAFKA_SSL_KEY_LOCATION`, `KAFKA_SSL_KEY_PASSWORD`
- `SCHEMA_REGISTRY_USERNAME`, `SCHEMA_REGISTRY_PASSWORD`
- `SCHEMA_REGISTRY_VERIFY_SSL`, `SCHEMA_REGISTRY_CA_BUNDLE`
- `AVRO_PUBLISH_MAX_ATTEMPTS`, `AVRO_PUBLISH_RETRY_BACKOFF_MS`
- `AVRO_DLQ_ENABLED`, `AVRO_DLQ_TOPIC`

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
- Avro publisher abstraction implemented with backends: `noop`, `stdout`, `kafka`.
- Emit hooks wired from runtime persistence paths:
  - `persist_user_message` / `start_assistant_message_stream` / `persist_assistant_message`
  - `persist_request_state`
  - `persist_request_record`
  - `persist_llm_transaction`
- CI contract validation script added: `scripts/validate_avro_schemas.py`.
- Schema Registry compatibility checker added: `scripts/check_schema_registry_compat.py`.
- Spark/Iceberg starter templates added:
  - `spark/jobs/chat_events_to_iceberg.py`
  - `spark/sql/iceberg_chat_events.sql`
- Kafka publisher hardening added:
  - producer idempotence/acks/retries/delivery timeouts,
  - registry auth/TLS options,
  - retry and DLQ flow for failed publishes.
- Spark ingestion now decodes Confluent Avro payloads by schema-id via Schema Registry.
- Late-arrival policy and dedupe added to Spark template:
  - watermark + `event_id` dedupe,
  - split to `chat_events_raw` and `chat_events_late` tables.
- DLQ replay script added: `scripts/replay_avro_dlq.py`.
- Prometheus-style streaming counters exposed at backend endpoint `GET /metrics`.
- Spark decode failure counter emitted in streaming job logs (`spark_avro_decode_failure_total`).
- PromQL alert pack added: `docs/STREAMING_ALERTS_PROMQL.md`.
- Dashboard query pack added: `docs/STREAMING_DASHBOARD_QUERIES.md`.
- Freshness/lag gauges added:
  - `avro_publish_last_success_unixtime`
  - `avro_publish_event_lag_ms`
- Release gate checklist added: `docs/STREAMING_RELEASE_READINESS_CHECKLIST.md`.

## Not done yet

- Data quality monitors and replay automation.
- Full Avro re-publish preserving original wire payload for lossless replay (current DLQ replay is JSON envelope based).
