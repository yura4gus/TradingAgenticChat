from __future__ import annotations

import io
import json
import os
import struct
from functools import lru_cache

import fastavro
import httpx
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, udf
from pyspark.sql.types import StringType, StructField, StructType


def _event_header_schema() -> StructType:
    return StructType(
        [
            StructField("event_type", StringType(), False),
            StructField("workspace_id", StringType(), False),
            StructField("conversation_id", StringType(), False),
            StructField("request_id", StringType(), True),
            StructField("event_id", StringType(), False),
        ]
    )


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

    normalized = parsed.select(
        col("event.event_type").alias("event_type"),
        col("event.workspace_id").alias("workspace_id"),
        col("event.conversation_id").alias("conversation_id"),
        col("event.request_id").alias("request_id"),
        col("event.event_id").alias("event_id"),
        col("timestamp").alias("ingested_at"),
        col("topic").alias("source_topic"),
        col("value_json").alias("payload_json"),
    ).where(col("event_type").isNotNull())

    (
        normalized.writeStream.outputMode("append")
        .option("checkpointLocation", checkpoint)
        .trigger(processingTime="30 seconds")
        .foreachBatch(lambda df, _: df.writeTo("lakehouse.analytics.chat_events_raw").append())
        .start()
        .awaitTermination()
    )


if __name__ == "__main__":
    main()
