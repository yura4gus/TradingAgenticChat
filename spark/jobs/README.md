# Spark Ingestion Templates

This directory contains starter jobs for ingesting Avro contracts from Kafka
and writing curated Iceberg tables.

## Included templates

- `chat_events_to_iceberg.py` - generic Avro decode + route by event type.

## Runtime assumptions

- Spark 3.5+ with Kafka and Iceberg connectors.
- Schema Registry access for schema-id resolution OR static schema text from files.
- Kafka payload follows Confluent wire format (magic-byte + schema-id + avro-bytes).

## Suggested submit command

```bash
spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.1,org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.6.1 \
  spark/jobs/chat_events_to_iceberg.py
```
