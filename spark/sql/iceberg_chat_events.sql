-- Iceberg table bootstrap for Avro-ingested chat events

CREATE NAMESPACE IF NOT EXISTS lakehouse.analytics;

CREATE TABLE IF NOT EXISTS lakehouse.analytics.chat_events_raw (
  event_id STRING,
  event_type STRING,
  event_time TIMESTAMP,
  workspace_id STRING,
  conversation_id STRING,
  request_id STRING,
  ingested_at TIMESTAMP,
  source_topic STRING,
  payload_json STRING,
  is_late BOOLEAN
)
USING iceberg
PARTITIONED BY (days(ingested_at));

CREATE TABLE IF NOT EXISTS lakehouse.analytics.chat_events_late (
  event_id STRING,
  event_type STRING,
  event_time TIMESTAMP,
  workspace_id STRING,
  conversation_id STRING,
  request_id STRING,
  ingested_at TIMESTAMP,
  source_topic STRING,
  payload_json STRING,
  is_late BOOLEAN
)
USING iceberg
PARTITIONED BY (days(ingested_at));
