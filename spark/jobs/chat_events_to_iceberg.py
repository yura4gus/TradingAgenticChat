from __future__ import annotations

import os

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json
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

    spark = _build_spark()

    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", kafka_servers)
        .option("subscribe", topics)
        .option("startingOffsets", "latest")
        .load()
    )

    # Placeholder decode path: producer can additionally emit JSON in debug channel.
    # For full Confluent Avro decode, replace with a schema-registry aware UDF.
    decoded = raw.selectExpr("CAST(value AS STRING) AS value_json", "topic", "timestamp")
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
