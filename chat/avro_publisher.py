"""Avro event publisher abstraction for Kafka/Spark/Iceberg contracts."""

from __future__ import annotations

import io
import json
import os
import struct
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from logging_config import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class AvroTopicMapping:
    message_created: str
    request_state_changed: str
    request_recorded: str
    llm_transaction: str


@dataclass(frozen=True)
class AvroPublisherConfig:
    enabled: bool
    backend: str
    schema_dir: str
    kafka_bootstrap_servers: str
    kafka_client_id: str
    kafka_acks: str
    kafka_enable_idempotence: bool
    kafka_retries: int
    kafka_delivery_timeout_ms: int
    kafka_linger_ms: int
    schema_registry_url: str
    schema_registry_auto_register: bool
    schema_registry_subject_suffix: str
    topics: AvroTopicMapping


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on"}


def load_avro_publisher_config() -> AvroPublisherConfig:
    return AvroPublisherConfig(
        enabled=_env_bool("AVRO_PUBLISHER_ENABLED", False),
        backend=os.environ.get("AVRO_PUBLISHER_BACKEND", "stdout").strip().lower() or "stdout",
        schema_dir=os.environ.get("AVRO_SCHEMA_DIR", "schemas/avro").strip() or "schemas/avro",
        kafka_bootstrap_servers=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "").strip(),
        kafka_client_id=os.environ.get("KAFKA_CLIENT_ID", "ratexai-chat").strip() or "ratexai-chat",
        kafka_acks=os.environ.get("KAFKA_ACKS", "all").strip() or "all",
        kafka_enable_idempotence=_env_bool("KAFKA_ENABLE_IDEMPOTENCE", True),
        kafka_retries=int(os.environ.get("KAFKA_RETRIES", "1000000") or "1000000"),
        kafka_delivery_timeout_ms=int(
            os.environ.get("KAFKA_DELIVERY_TIMEOUT_MS", "120000") or "120000"
        ),
        kafka_linger_ms=int(os.environ.get("KAFKA_LINGER_MS", "20") or "20"),
        schema_registry_url=os.environ.get("SCHEMA_REGISTRY_URL", "").strip(),
        schema_registry_auto_register=_env_bool("SCHEMA_REGISTRY_AUTO_REGISTER", True),
        schema_registry_subject_suffix=os.environ.get("SCHEMA_REGISTRY_SUBJECT_SUFFIX", "").strip(),
        topics=AvroTopicMapping(
            message_created=os.environ.get(
                "AVRO_TOPIC_CHAT_MESSAGE_CREATED", "chat.events.message.created"
            ).strip(),
            request_state_changed=os.environ.get(
                "AVRO_TOPIC_CHAT_REQUEST_STATE_CHANGED", "chat.events.request.state_changed"
            ).strip(),
            request_recorded=os.environ.get(
                "AVRO_TOPIC_CHAT_REQUEST_RECORDED", "chat.events.request.recorded"
            ).strip(),
            llm_transaction=os.environ.get(
                "AVRO_TOPIC_CHAT_LLM_TRANSACTION", "chat.events.llm.transaction"
            ).strip(),
        ),
    )


class BaseAvroPublisher:
    async def publish(
        self, *, subject: str, topic: str, payload: dict[str, Any]
    ) -> None:  # pragma: no cover
        raise NotImplementedError


class NoopAvroPublisher(BaseAvroPublisher):
    async def publish(self, *, subject: str, topic: str, payload: dict[str, Any]) -> None:
        return


class StdoutAvroPublisher(BaseAvroPublisher):
    async def publish(self, *, subject: str, topic: str, payload: dict[str, Any]) -> None:
        logger.info(
            "Avro event published",
            extra={
                "event": "avro_publish",
                "subject": subject,
                "topic": topic,
                "payload": payload,
            },
        )


class KafkaAvroPublisher(BaseAvroPublisher):
    def __init__(self, config: AvroPublisherConfig) -> None:
        self._config = config
        self._producer = None
        self._fastavro = None
        self._schema_id_cache: dict[str, int] = {}

    def _subject_for_registry(self, subject: str) -> str:
        suffix = self._config.schema_registry_subject_suffix
        return f"{subject}{suffix}" if suffix else subject

    def _get_producer(self):
        if self._producer is not None:
            return self._producer
        from confluent_kafka import Producer  # type: ignore

        self._producer = Producer(
            {
                "bootstrap.servers": self._config.kafka_bootstrap_servers,
                "client.id": self._config.kafka_client_id,
                "acks": self._config.kafka_acks,
                "enable.idempotence": self._config.kafka_enable_idempotence,
                "retries": self._config.kafka_retries,
                "delivery.timeout.ms": self._config.kafka_delivery_timeout_ms,
                "linger.ms": self._config.kafka_linger_ms,
            }
        )
        return self._producer

    def _load_fastavro(self):
        if self._fastavro is not None:
            return self._fastavro
        import fastavro  # type: ignore

        self._fastavro = fastavro
        return self._fastavro

    def _encode_avro(self, subject: str, payload: dict[str, Any]) -> bytes:
        schema_path = Path(self._config.schema_dir) / f"{subject}.avsc"
        schema_data = json.loads(schema_path.read_text(encoding="utf-8"))
        fastavro = self._load_fastavro()
        parsed = fastavro.parse_schema(schema_data)
        buff = io.BytesIO()
        fastavro.schemaless_writer(buff, parsed, payload)
        return buff.getvalue()

    def _delivery_callback(self, err, msg) -> None:  # pragma: no cover
        if err is not None:
            logger.error(
                "Kafka Avro delivery failed",
                extra={
                    "event": "avro_delivery_failed",
                    "topic": msg.topic() if msg else "",
                    "error": str(err),
                },
            )

    def _registry_request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict:
        if not self._config.schema_registry_url:
            raise RuntimeError("SCHEMA_REGISTRY_URL is required for kafka backend")
        url = self._config.schema_registry_url.rstrip("/") + path
        with httpx.Client(timeout=10.0) as client:
            response = client.request(
                method,
                url,
                headers={"Content-Type": "application/vnd.schemaregistry.v1+json"},
                json=payload,
            )
            if response.status_code >= 400:
                raise RuntimeError(
                    "schema registry request failed: "
                    f"{method} {path} -> {response.status_code} {response.text}"
                )
            return response.json() if response.content else {}

    def _resolve_schema_id(self, subject: str) -> int:
        if subject in self._schema_id_cache:
            return self._schema_id_cache[subject]

        registry_subject = self._subject_for_registry(subject)
        schema_path = Path(self._config.schema_dir) / f"{subject}.avsc"
        schema_text = schema_path.read_text(encoding="utf-8")

        try:
            data = self._registry_request("GET", f"/subjects/{registry_subject}/versions/latest")
            schema_id = int(data.get("id"))
            self._schema_id_cache[subject] = schema_id
            return schema_id
        except Exception:
            if not self._config.schema_registry_auto_register:
                raise

        data = self._registry_request(
            "POST",
            f"/subjects/{registry_subject}/versions",
            payload={"schema": schema_text},
        )
        schema_id = int(data.get("id"))
        self._schema_id_cache[subject] = schema_id
        return schema_id

    def _confluent_wire_payload(self, schema_id: int, avro_payload: bytes) -> bytes:
        return b"\x00" + struct.pack(">I", schema_id) + avro_payload

    async def publish(self, *, subject: str, topic: str, payload: dict[str, Any]) -> None:
        producer = self._get_producer()
        encoded = self._encode_avro(subject, payload)
        schema_id = self._resolve_schema_id(subject)
        value = self._confluent_wire_payload(schema_id, encoded)
        producer.produce(
            topic=topic,
            value=value,
            headers={
                "avro-subject": subject,
                "avro-schema-id": str(schema_id),
                "schema-registry-url": self._config.schema_registry_url,
            },
            on_delivery=self._delivery_callback,
        )
        producer.poll(0)


_publisher: BaseAvroPublisher | None = None
_schemas: dict[str, dict[str, Any]] = {}


def _schema_file(subject: str, config: AvroPublisherConfig) -> Path:
    return Path(config.schema_dir) / f"{subject}.avsc"


def _load_schema(subject: str, config: AvroPublisherConfig) -> dict[str, Any]:
    if subject in _schemas:
        return _schemas[subject]
    data = json.loads(_schema_file(subject, config).read_text(encoding="utf-8"))
    _schemas[subject] = data
    return data


def _validate_payload_against_schema(payload: dict[str, Any], schema: dict[str, Any]) -> None:
    fields = schema.get("fields", [])
    if not isinstance(fields, list):
        raise ValueError("invalid schema fields")

    for field in fields:
        if not isinstance(field, dict):
            continue
        name = field.get("name")
        if not isinstance(name, str) or not name:
            continue
        field_type = field.get("type")
        has_default = "default" in field
        is_nullable_union = isinstance(field_type, list) and "null" in field_type
        if name not in payload and not has_default and not is_nullable_union:
            raise ValueError(f"missing required field: {name}")


def _build_base_event(
    *,
    event_type: str,
    workspace_id: str,
    conversation_id: str,
) -> dict[str, Any]:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "occurred_at": int(time.time() * 1000),
        "workspace_id": workspace_id,
        "conversation_id": conversation_id,
    }


def get_avro_publisher() -> BaseAvroPublisher:
    global _publisher
    if _publisher is not None:
        return _publisher

    config = load_avro_publisher_config()
    if not config.enabled:
        _publisher = NoopAvroPublisher()
        return _publisher

    if config.backend == "kafka":
        try:
            _publisher = KafkaAvroPublisher(config)
            return _publisher
        except Exception:
            logger.exception("Failed to initialize Kafka Avro publisher, falling back to stdout")
            _publisher = StdoutAvroPublisher()
            return _publisher

    _publisher = StdoutAvroPublisher()
    return _publisher


async def publish_message_created(
    *,
    workspace_id: str,
    conversation_id: str,
    message_id: str,
    role: str,
    status: str,
    stream_status: str,
    chat_id: str | None,
    request_id: str | None,
    sender_user_id: str | None,
    sender_agent_id: str | None,
    text_preview: str | None,
    error_text: str | None,
    parts: list[dict[str, Any]],
    metadata: dict[str, Any] | None,
) -> None:
    config = load_avro_publisher_config()
    if not config.enabled:
        return
    subject = "chat.message.created.v1"
    payload = _build_base_event(
        event_type=subject,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
    )
    payload.update(
        {
            "chat_id": chat_id,
            "request_id": request_id,
            "message_id": message_id,
            "role": role,
            "status": status,
            "stream_status": stream_status,
            "sender_user_id": sender_user_id,
            "sender_agent_id": sender_agent_id,
            "text_preview": text_preview,
            "error_text": error_text,
            "parts": parts,
            "metadata_json": json.dumps(metadata or {}),
        }
    )
    _validate_payload_against_schema(payload, _load_schema(subject, config))
    await get_avro_publisher().publish(
        subject=subject,
        topic=config.topics.message_created,
        payload=payload,
    )


async def publish_request_state_changed(
    *,
    workspace_id: str,
    conversation_id: str,
    request_id: str,
    chat_id: str | None,
    user_id: str | None,
    request_kind: str,
    stage: str | None,
    status: str,
    progress: int,
    asset_symbol: str | None,
    context_refs_json: str | None,
    metadata: dict[str, Any] | None,
) -> None:
    config = load_avro_publisher_config()
    if not config.enabled:
        return
    subject = "chat.request.state_changed.v1"
    payload = _build_base_event(
        event_type=subject,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
    )
    payload.update(
        {
            "chat_id": chat_id,
            "request_id": request_id,
            "user_id": user_id,
            "request_kind": request_kind,
            "stage": stage,
            "status": status,
            "progress": int(progress),
            "asset_symbol": asset_symbol,
            "context_refs_json": context_refs_json,
            "metadata_json": json.dumps(metadata or {}),
        }
    )
    _validate_payload_against_schema(payload, _load_schema(subject, config))
    await get_avro_publisher().publish(
        subject=subject,
        topic=config.topics.request_state_changed,
        payload=payload,
    )


async def publish_request_recorded(
    *,
    workspace_id: str,
    conversation_id: str,
    request_id: str,
    chat_id: str | None,
    request_kind: str | None,
    asset_symbol: str | None,
    status: str | None,
    duration_ms: int | None,
    completion_summary: str | None,
    final_outcome: str | None,
    record_json: str,
    idempotency_key: str | None,
    metadata: dict[str, Any] | None,
) -> None:
    config = load_avro_publisher_config()
    if not config.enabled:
        return
    subject = "chat.request.recorded.v1"
    payload = _build_base_event(
        event_type=subject,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
    )
    payload.update(
        {
            "chat_id": chat_id,
            "request_id": request_id,
            "request_kind": request_kind,
            "asset_symbol": asset_symbol,
            "status": status,
            "duration_ms": duration_ms,
            "completion_summary": completion_summary,
            "final_outcome": final_outcome,
            "record_json": record_json,
            "idempotency_key": idempotency_key,
            "metadata_json": json.dumps(metadata or {}),
        }
    )
    _validate_payload_against_schema(payload, _load_schema(subject, config))
    await get_avro_publisher().publish(
        subject=subject,
        topic=config.topics.request_recorded,
        payload=payload,
    )


async def publish_llm_transaction(
    *,
    workspace_id: str,
    conversation_id: str,
    request_id: str,
    user_id: str | None,
    provider: str,
    model: str,
    status: str,
    tokens_in: int,
    tokens_out: int,
    latency_ms: int,
    cost_usd: float,
    purpose: str | None,
    metadata: dict[str, Any] | None,
) -> None:
    config = load_avro_publisher_config()
    if not config.enabled:
        return
    subject = "chat.llm.transaction.v1"
    payload = _build_base_event(
        event_type=subject,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
    )
    payload.update(
        {
            "request_id": request_id,
            "user_id": user_id,
            "provider": provider,
            "model": model,
            "status": status,
            "tokens_in": int(tokens_in),
            "tokens_out": int(tokens_out),
            "latency_ms": int(latency_ms),
            "cost_usd": float(cost_usd),
            "purpose": purpose,
            "metadata_json": json.dumps(metadata or {}),
        }
    )
    _validate_payload_against_schema(payload, _load_schema(subject, config))
    await get_avro_publisher().publish(
        subject=subject,
        topic=config.topics.llm_transaction,
        payload=payload,
    )
