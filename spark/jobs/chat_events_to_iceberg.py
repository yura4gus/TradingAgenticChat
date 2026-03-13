from __future__ import annotations

import io
import json
import os
import struct
from functools import lru_cache

import fastavro
import httpx
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import col, current_timestamp, from_json, udf
from pyspark.sql.types import LongType, StringType, StructField, StructType, TimestampType


def _event_header_schema() -> StructType:
    return StructType(
        [
            StructField("event_id", StringType(), False),
            StructField("event_type", StringType(), False),
            StructField("occurred_at", LongType(), False),
            StructField("workspace_id", StringType(), False),
            StructField("conversation_id", StringType(), False),
            StructField("request_id", StringType(), True),
        ]
    )


def _safe_positive_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)) or default)
    except Exception:
        return default
    return max(1, value)


def _write_batch(
    df: DataFrame,
    _batch_id: int,
    *,
    raw_table: str,
    late_table: str,
) -> None:
    late_df = df.where(col("is_late"))
    ontime_df = df.where(~col("is_late"))

    if not late_df.rdd.isEmpty():
        late_df.writeTo(late_table).append()
    if not ontime_df.rdd.isEmpty():
        ontime_df.writeTo(raw_table).append()


def _report_decode_failures(df: DataFrame, _batch_id: int) -> None:
    count = df.count()
    if count <= 0:
        return
    print(f"spark_avro_decode_failure_total {count}")


@lru_cache(maxsize=512)
def _schema_by_id(schema_registry_url: str, schema_id: int) -> dict:
    url = schema_registry_url.rstrip("/") + f"/schemas/ids/{schema_id}"
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        body = resp.json()
    schema_text = body.get("schema", "")
    return fastavro.parse_schema(json.loads(schema_text))


def _decode_confluent_avro(
    payload: bytes | None,
    schema_registry_url: str,
) -> str | None:
    if payload is None or len(payload) < 5:
        return None
    if payload[0] != 0:
        return None

    try:
        schema_id = struct.unpack(">I", payload[1:5])[0]
        parsed_schema = _schema_by_id(schema_registry_url, schema_id)
        buff = io.BytesIO(payload[5:])
        record = fastavro.schemaless_reader(buff, parsed_schema)
        return json.dumps(record, separators=(",", ":"), ensure_ascii=False)
    except Exception:
        return None


def _build_spark() -> SparkSession:
    return (
        SparkSession.builder.appName("chat-events-to-iceberg")
        .config(
            "spark.sql.extensions",
            "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        )
        .config("spark.sql.catalog.lakehouse", "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.lakehouse.type", "hadoop")
        .config(
            "spark.sql.catalog.lakehouse.warehouse",
            os.environ.get("ICEBERG_WAREHOUSE", "s3://warehouse"),
        )
        .getOrCreate()
    )


def main() -> None:
    kafka_servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    topics = os.environ.get(
        "CHAT_EVENT_TOPICS",
        "chat.events.message.created,chat.events.request.state_changed,chat.events.request.recorded,chat.events.llm.transaction",
    )
    checkpoint = os.environ.get("SPARK_CHECKPOINT_PATH", "/tmp/ratexai/checkpoints/chat_events")
    schema_registry_url = os.environ.get("SCHEMA_REGISTRY_URL", "http://localhost:8081")
    raw_table = os.environ.get("ICEBERG_EVENTS_RAW_TABLE", "lakehouse.analytics.chat_events_raw")
    late_table = os.environ.get("ICEBERG_EVENTS_LATE_TABLE", "lakehouse.analytics.chat_events_late")
    late_arrival_seconds = _safe_positive_int("SPARK_LATE_ARRIVAL_SECONDS", 3600)
    watermark_seconds = _safe_positive_int("SPARK_WATERMARK_SECONDS", 7200)

    spark = _build_spark()

    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", kafka_servers)
        .option("subscribe", topics)
        .option("startingOffsets", "latest")
        .load()
    )

    decode_udf = udf(
        lambda value: _decode_confluent_avro(value, schema_registry_url),
        StringType(),
    )
    decoded = raw.select(
        decode_udf(col("value")).alias("value_json"),
        col("topic"),
        col("timestamp"),
    )
    parsed = decoded.select(
        from_json(col("value_json"), _event_header_schema()).alias("event"),
        col("topic"),
        col("timestamp"),
        col("value_json"),
    )

    decode_failures = decoded.where(col("value_json").isNull())

    normalized = parsed.select(
        col("event.event_id").alias("event_id"),
        col("event.event_type").alias("event_type"),
        (col("event.occurred_at") / 1000).cast(TimestampType()).alias("event_time"),
        col("event.workspace_id").alias("workspace_id"),
        col("event.conversation_id").alias("conversation_id"),
        col("event.request_id").alias("request_id"),
        col("timestamp").alias("ingested_at"),
        col("topic").alias("source_topic"),
        col("value_json").alias("payload_json"),
    ).where(
        col("event_type").isNotNull() & col("event_id").isNotNull() & col("event_time").isNotNull()
    )

    enriched = normalized.withColumn(
        "is_late",
        col("event_time") < (current_timestamp() - f"INTERVAL {late_arrival_seconds} SECONDS"),
    )

    deduped = enriched.withWatermark("event_time", f"{watermark_seconds} seconds").dropDuplicates(
        ["event_id"]
    )

    decode_failure_query = (
        decode_failures.writeStream.outputMode("append")
        .option("checkpointLocation", f"{checkpoint}_decode_failures")
        .trigger(processingTime="30 seconds")
        .foreachBatch(_report_decode_failures)
        .start()
    )

    main_query = (
        deduped.writeStream.outputMode("append")
        .option("checkpointLocation", checkpoint)
        .trigger(processingTime="30 seconds")
        .foreachBatch(
            lambda df, bid: _write_batch(
                df,
                bid,
                raw_table=raw_table,
                late_table=late_table,
            )
        )
        .start()
    )
    try:
        main_query.awaitTermination()
    finally:
        decode_failure_query.stop()


if __name__ == "__main__":
    main()
