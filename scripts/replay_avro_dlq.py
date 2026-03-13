from __future__ import annotations

import json
import os
import signal
import sys
import time


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required env: {name}")
    return value


def main() -> int:
    from confluent_kafka import Consumer, Producer  # type: ignore

    bootstrap = _required_env("KAFKA_BOOTSTRAP_SERVERS")
    dlq_topic = os.environ.get("AVRO_DLQ_TOPIC", "chat.events.dlq").strip() or "chat.events.dlq"
    replay_group = os.environ.get("AVRO_DLQ_REPLAY_GROUP", "ratexai-dlq-replay").strip()
    dry_run = os.environ.get("AVRO_DLQ_REPLAY_DRY_RUN", "true").strip().lower() == "true"

    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": replay_group,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    producer = Producer({"bootstrap.servers": bootstrap})

    running = True

    def _stop(_sig, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    consumer.subscribe([dlq_topic])
    print(f"[dlq-replay] consuming topic={dlq_topic} dry_run={dry_run}")

    try:
        while running:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                print(f"[dlq-replay] consumer error: {msg.error()}")
                continue

            try:
                payload = json.loads((msg.value() or b"{}").decode("utf-8"))
                source_topic = str(payload.get("source_topic") or "").strip()
                if not source_topic:
                    print("[dlq-replay] skip record without source_topic")
                    consumer.commit(message=msg, asynchronous=False)
                    continue

                original_payload = payload.get("payload")
                if original_payload is None:
                    print("[dlq-replay] skip record without payload")
                    consumer.commit(message=msg, asynchronous=False)
                    continue

                if dry_run:
                    print(f"[dlq-replay] dry-run replay candidate -> topic={source_topic}")
                    consumer.commit(message=msg, asynchronous=False)
                    continue

                producer.produce(
                    topic=source_topic,
                    value=json.dumps(original_payload, separators=(",", ":")).encode("utf-8"),
                    headers={"x-dlq-replay": "true", "x-dlq-origin-topic": dlq_topic},
                )
                producer.flush(10)
                consumer.commit(message=msg, asynchronous=False)
                print(f"[dlq-replay] replayed -> topic={source_topic}")
            except Exception as exc:
                print(f"[dlq-replay] failed to replay record: {exc}")
                time.sleep(0.2)
    finally:
        consumer.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
