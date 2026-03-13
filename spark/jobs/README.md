# Spark Ingestion Templates

This directory contains starter jobs for ingesting Avro contracts from Kafka
and writing curated Iceberg tables.

## Included templates

- `chat_events_to_iceberg.py` - Confluent Avro decode by schema-id from Schema Registry + Iceberg write.

## Late arrival and dedupe policy

- Watermark-based dedupe by `event_id`.
- Records older than `SPARK_LATE_ARRIVAL_SECONDS` are written to
  `lakehouse.analytics.chat_events_late`.
- Main stream table: `lakehouse.analytics.chat_events_raw`.

Environment knobs:

- `SPARK_LATE_ARRIVAL_SECONDS` (default `3600`)
- `SPARK_WATERMARK_SECONDS` (default `7200`)
- `ICEBERG_EVENTS_RAW_TABLE`
- `ICEBERG_EVENTS_LATE_TABLE`

## Runtime assumptions

- Spark 3.5+ with Kafka and Iceberg connectors.
- Python deps on executors: `fastavro`, `httpx`.
- Schema Registry access via `SCHEMA_REGISTRY_URL`.
- Kafka payload in Confluent wire format (magic-byte + schema-id + avro-bytes).

## Suggested submit command

```bash
spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.1,org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.6.1 \
  spark/jobs/chat_events_to_iceberg.py
```
