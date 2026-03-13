-- Iceberg table bootstrap for Avro-ingested chat events

CREATE NAMESPACE IF NOT EXISTS lakehouse.analytics;

CREATE TABLE IF NOT EXISTS lakehouse.analytics.chat_events_raw (
  event_type STRING,
  workspace_id STRING,
  conversation_id STRING,
  request_id STRING,
  event_id STRING,
  ingested_at TIMESTAMP,
  source_topic STRING,
  payload_json STRING
)
USING iceberg
PARTITIONED BY (days(ingested_at));
