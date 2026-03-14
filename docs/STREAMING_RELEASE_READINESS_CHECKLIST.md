# Streaming Release Readiness Checklist

Date: 2026-03-13
Scope: Kafka + Schema Registry + Avro publisher + Spark + Iceberg + DLQ + alerts
Use this checklist before enabling Avro streaming in staging/production.

## 1) Environment and Secrets

- [ ] `AVRO_PUBLISHER_ENABLED=true` only in target environment.
- [ ] `AVRO_PUBLISHER_BACKEND=kafka` set in deployment config.
- [ ] `KAFKA_BOOTSTRAP_SERVERS` points to production/staging brokers.
- [ ] `KAFKA_CLIENT_ID` is unique per service/environment.
- [ ] Kafka auth set (if required):
  - [ ] `KAFKA_SECURITY_PROTOCOL`
  - [ ] `KAFKA_SASL_MECHANISM`
  - [ ] `KAFKA_SASL_USERNAME`
  - [ ] `KAFKA_SASL_PASSWORD`
- [ ] Kafka TLS set (if required):
  - [ ] `KAFKA_SSL_CA_LOCATION`
  - [ ] `KAFKA_SSL_CERTIFICATE_LOCATION`
  - [ ] `KAFKA_SSL_KEY_LOCATION`
  - [ ] `KAFKA_SSL_KEY_PASSWORD`
- [ ] Schema Registry config set:
  - [ ] `SCHEMA_REGISTRY_URL`
  - [ ] `SCHEMA_REGISTRY_USERNAME`/`SCHEMA_REGISTRY_PASSWORD` (if auth enabled)
  - [ ] `SCHEMA_REGISTRY_VERIFY_SSL` and `SCHEMA_REGISTRY_CA_BUNDLE` (if TLS/custom CA)
- [ ] Topic overrides verified (if not default):
  - [ ] `AVRO_TOPIC_CHAT_MESSAGE_CREATED`
  - [ ] `AVRO_TOPIC_CHAT_REQUEST_STATE_CHANGED`
  - [ ] `AVRO_TOPIC_CHAT_REQUEST_RECORDED`
  - [ ] `AVRO_TOPIC_CHAT_LLM_TRANSACTION`

## 2) Broker and Topic Readiness

- [ ] Main topics exist with expected retention/replication:
  - [ ] `chat.events.message.created`
  - [ ] `chat.events.request.state_changed`
  - [ ] `chat.events.request.recorded`
  - [ ] `chat.events.llm.transaction`
- [ ] DLQ topic exists:
  - [ ] `AVRO_DLQ_TOPIC` (default `chat.events.dlq`)
- [ ] Partition count and RF sized for expected QPS.
- [ ] ACLs applied for producer principal (write to main topics + DLQ).
- [ ] ACLs applied for replay principal (read DLQ + write source topics).

## 3) Schema Registry Governance

- [ ] Compatibility mode set to `BACKWARD` for all subjects.
- [ ] Local schema validation passes:

```bash
make contracts-check
```

- [ ] Registry compatibility check passes:

```bash
make contracts-compat
```

- [ ] Subject set verified (with suffix policy if used):
  - [ ] `chat.message.created.v1`
  - [ ] `chat.request.state_changed.v1`
  - [ ] `chat.request.recorded.v1`
  - [ ] `chat.llm.transaction.v1`

## 4) App Runtime Safety Controls

- [ ] Retry policy configured:
  - [ ] `AVRO_PUBLISH_MAX_ATTEMPTS`
  - [ ] `AVRO_PUBLISH_RETRY_BACKOFF_MS`
- [ ] Delivery guarantees configured:
  - [ ] `KAFKA_ACKS=all`
  - [ ] `KAFKA_ENABLE_IDEMPOTENCE=true`
  - [ ] `KAFKA_RETRIES` high enough
  - [ ] `KAFKA_DELIVERY_TIMEOUT_MS` and `KAFKA_LINGER_MS` tuned
- [ ] DLQ enabled for production:
  - [ ] `AVRO_DLQ_ENABLED=true`
  - [ ] `AVRO_DLQ_TOPIC` configured

## 5) Database and API Preconditions

- [ ] Sprint-1 Alembic migrations applied: `001..005`.
- [ ] If writing LLM transactions to DB, phase-2 table exists (`llm_transactions` from rev `008`).
- [ ] API endpoints available and authenticated:
  - [ ] `POST /project/threads`
  - [ ] `GET /api/chat/{chat_id}`
  - [ ] `GET /api/chat/{chat_id}/messages`
  - [ ] `GET /api/messages/{conversation_id}`
  - [ ] `GET /metrics`

## 6) Spark + Iceberg Readiness

- [ ] Iceberg tables created:
  - [ ] `lakehouse.analytics.chat_events_raw`
  - [ ] `lakehouse.analytics.chat_events_late`
- [ ] SQL bootstrap applied:

```bash
# apply spark/sql/iceberg_chat_events.sql in your Spark SQL environment
```

- [ ] Spark job configured:
  - [ ] `KAFKA_BOOTSTRAP_SERVERS`
  - [ ] `SCHEMA_REGISTRY_URL`
  - [ ] `SPARK_CHECKPOINT_PATH`
  - [ ] `ICEBERG_EVENTS_RAW_TABLE`
  - [ ] `ICEBERG_EVENTS_LATE_TABLE`
  - [ ] `SPARK_LATE_ARRIVAL_SECONDS`
  - [ ] `SPARK_WATERMARK_SECONDS`
- [ ] Python deps on Spark executors include `fastavro` + `httpx`.

## 7) Observability and Alerting

- [ ] `/metrics` scraped by Prometheus.
- [ ] Alert rules from `docs/STREAMING_ALERTS_PROMQL.md` loaded.
- [ ] Dashboard queries from `docs/STREAMING_DASHBOARD_QUERIES.md` added to Grafana.
- [ ] Verify counters increment during synthetic flow:
  - [ ] `avro_publish_success_total`
  - [ ] `avro_publish_retry_total`
  - [ ] `avro_publish_failure_total`
  - [ ] `avro_dlq_published_total`
- [ ] Verify gauges update:
  - [ ] `avro_publish_last_success_unixtime`
  - [ ] `avro_publish_event_lag_ms`
- [ ] Spark decode failure line monitored (`spark_avro_decode_failure_total`).

## 8) DLQ and Replay Readiness

- [ ] Dry-run replay works:

```bash
export AVRO_DLQ_REPLAY_DRY_RUN=true
make dlq-replay
```

- [ ] Real replay tested in staging:

```bash
export AVRO_DLQ_REPLAY_DRY_RUN=false
make dlq-replay
```

- [ ] Replay metrics collected and dashboarded:
  - [ ] `avro_dlq_replay_records_seen_total`
  - [ ] `avro_dlq_replay_records_replayed_total`
  - [ ] `avro_dlq_replay_records_failed_total`
  - [ ] `avro_dlq_replay_consumer_errors_total`

## 9) Verification Scenario (Go/No-Go)

- [ ] Run controlled E2E scenario:
  1. User sends message.
  2. Request state transitions emitted.
  3. Assistant response completes.
  4. LLM transaction emitted.
  5. Refresh/reconnect restores chat from DB.
- [ ] Validate event arrival in Kafka for all 4 subjects.
- [ ] Validate Spark writes to Iceberg raw table.
- [ ] Validate intentionally late event lands in late table.
- [ ] Validate DLQ path using forced broker/registry fault.

## 10) Rollback Plan

- [ ] Fast rollback switch prepared:
  - set `AVRO_PUBLISHER_ENABLED=false`
- [ ] DLQ consumer/replay can continue independently.
- [ ] API/chat persistence remains functional without Avro publisher.
- [ ] Incident owner and communication channel assigned.

## Sign-off

- [ ] Backend lead
- [ ] Data platform lead (Spark/Iceberg)
- [ ] SRE/on-call
- [ ] Product owner

Release decision:

- [ ] GO
- [ ] NO-GO
