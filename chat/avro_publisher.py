"""Avro event publisher abstraction for Kafka/Spark/Iceberg contracts."""

from __future__ import annotations

import asyncio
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

from chat.streaming_metrics import inc_counter, set_gauge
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
    kafka_security_protocol: str
    kafka_sasl_mechanism: str
    kafka_sasl_username: str
    kafka_sasl_password: str
    kafka_ssl_ca_location: str
    kafka_ssl_certificate_location: str
    kafka_ssl_key_location: str
    kafka_ssl_key_password: str
    schema_registry_url: str
    schema_registry_auto_register: bool
    schema_registry_subject_suffix: str
    schema_registry_username: str
    schema_registry_password: str
    schema_registry_verify_ssl: bool
    schema_registry_ca_bundle: str
    publish_max_attempts: int
    publish_retry_backoff_ms: int
    dlq_enabled: bool
    dlq_topic: str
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
        kafka_security_protocol=os.environ.get("KAFKA_SECURITY_PROTOCOL", "").strip(),
        kafka_sasl_mechanism=os.environ.get("KAFKA_SASL_MECHANISM", "").strip(),
        kafka_sasl_username=os.environ.get("KAFKA_SASL_USERNAME", "").strip(),
        kafka_sasl_password=os.environ.get("KAFKA_SASL_PASSWORD", "").strip(),
        kafka_ssl_ca_location=os.environ.get("KAFKA_SSL_CA_LOCATION", "").strip(),
        kafka_ssl_certificate_location=os.environ.get("KAFKA_SSL_CERTIFICATE_LOCATION", "").strip(),
        kafka_ssl_key_location=os.environ.get("KAFKA_SSL_KEY_LOCATION", "").strip(),
        kafka_ssl_key_password=os.environ.get("KAFKA_SSL_KEY_PASSWORD", "").strip(),
        schema_registry_url=os.environ.get("SCHEMA_REGISTRY_URL", "").strip(),
        schema_registry_auto_register=_env_bool("SCHEMA_REGISTRY_AUTO_REGISTER", True),
        schema_registry_subject_suffix=os.environ.get("SCHEMA_REGISTRY_SUBJECT_SUFFIX", "").strip(),
        schema_registry_username=os.environ.get("SCHEMA_REGISTRY_USERNAME", "").strip(),
        schema_registry_password=os.environ.get("SCHEMA_REGISTRY_PASSWORD", "").strip(),
        schema_registry_verify_ssl=_env_bool("SCHEMA_REGISTRY_VERIFY_SSL", True),
        schema_registry_ca_bundle=os.environ.get("SCHEMA_REGISTRY_CA_BUNDLE", "").strip(),
        publish_max_attempts=max(1, int(os.environ.get("AVRO_PUBLISH_MAX_ATTEMPTS", "3") or "3")),
        publish_retry_backoff_ms=max(
            10,
            int(os.environ.get("AVRO_PUBLISH_RETRY_BACKOFF_MS", "250") or "250"),
        ),
        dlq_enabled=_env_bool("AVRO_DLQ_ENABLED", False),
        dlq_topic=os.environ.get("AVRO_DLQ_TOPIC", "chat.events.dlq").strip() or "chat.events.dlq",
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

        conf: dict[str, Any] = {
            "bootstrap.servers": self._config.kafka_bootstrap_servers,
            "client.id": self._config.kafka_client_id,
            "acks": self._config.kafka_acks,
            "enable.idempotence": self._config.kafka_enable_idempotence,
            "retries": self._config.kafka_retries,
            "delivery.timeout.ms": self._config.kafka_delivery_timeout_ms,
            "linger.ms": self._config.kafka_linger_ms,
        }
        if self._config.kafka_security_protocol:
            conf["security.protocol"] = self._config.kafka_security_protocol
        if self._config.kafka_sasl_mechanism:
            conf["sasl.mechanism"] = self._config.kafka_sasl_mechanism
        if self._config.kafka_sasl_username:
            conf["sasl.username"] = self._config.kafka_sasl_username
        if self._config.kafka_sasl_password:
            conf["sasl.password"] = self._config.kafka_sasl_password
        if self._config.kafka_ssl_ca_location:
            conf["ssl.ca.location"] = self._config.kafka_ssl_ca_location
        if self._config.kafka_ssl_certificate_location:
            conf["ssl.certificate.location"] = self._config.kafka_ssl_certificate_location
        if self._config.kafka_ssl_key_location:
            conf["ssl.key.location"] = self._config.kafka_ssl_key_location
        if self._config.kafka_ssl_key_password:
            conf["ssl.key.password"] = self._config.kafka_ssl_key_password

        self._producer = Producer(conf)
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
        auth = None
        if self._config.schema_registry_username:
            auth = (
                self._config.schema_registry_username,
                self._config.schema_registry_password,
            )
        verify: str | bool = self._config.schema_registry_verify_ssl
        if self._config.schema_registry_ca_bundle:
            verify = self._config.schema_registry_ca_bundle
        with httpx.Client(timeout=10.0) as client:
            response = client.request(
                method,
                url,
                headers={"Content-Type": "application/vnd.schemaregistry.v1+json"},
                json=payload,
                auth=auth,
                verify=verify,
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

    async def _send_to_dlq(
        self,
        *,
        source_topic: str,
        subject: str,
        payload: dict[str, Any],
        error_text: str,
    ) -> None:
        if not self._config.dlq_enabled:
            return
        producer = self._get_producer()
        dlq_payload = {
            "event": "avro_dlq_record",
            "source_topic": source_topic,
            "subject": subject,
            "error": error_text,
            "payload": payload,
            "occurred_at": int(time.time() * 1000),
        }
        producer.produce(
            topic=self._config.dlq_topic,
            value=json.dumps(dlq_payload, separators=(",", ":")).encode("utf-8"),
            headers={"content-type": "application/json"},
            on_delivery=self._delivery_callback,
        )
        producer.poll(0)
        inc_counter(
            "avro_dlq_published_total",
            source_topic=source_topic,
            subject=subject,
        )

    async def publish(self, *, subject: str, topic: str, payload: dict[str, Any]) -> None:
        producer = self._get_producer()
        for attempt in range(1, self._config.publish_max_attempts + 1):
            try:
                encoded = self._encode_avro(subject, payload)
                schema_id = self._resolve_schema_id(subject)
                value = self._confluent_wire_payload(schema_id, encoded)

                delivery_error: dict[str, str] = {}

                def _on_delivery(err, msg) -> None:  # pragma: no cover
                    if err is not None:
                        delivery_error["error"] = str(err)
                    self._delivery_callback(err, msg)

                producer.produce(
                    topic=topic,
                    value=value,
                    headers={
                        "avro-subject": subject,
                        "avro-schema-id": str(schema_id),
                        "schema-registry-url": self._config.schema_registry_url,
                    },
                    on_delivery=_on_delivery,
                )
                producer.flush(10)

                if delivery_error.get("error"):
                    inc_counter(
                        "avro_publish_delivery_failed_total",
                        topic=topic,
                        subject=subject,
                    )
                    raise RuntimeError(delivery_error["error"])
                inc_counter(
                    "avro_publish_success_total",
                    topic=topic,
                    subject=subject,
                )
                now_s = time.time()
                set_gauge(
                    "avro_publish_last_success_unixtime",
                    now_s,
                    topic=topic,
                    subject=subject,
                )
                occurred_at = payload.get("occurred_at")
                if isinstance(occurred_at, (int, float)):
                    lag_ms = max(0.0, (now_s * 1000.0) - float(occurred_at))
                    set_gauge(
                        "avro_publish_event_lag_ms",
                        lag_ms,
                        topic=topic,
                        subject=subject,
                    )
                return
            except Exception as exc:
                if attempt < self._config.publish_max_attempts:
                    inc_counter(
                        "avro_publish_retry_total",
                        topic=topic,
                        subject=subject,
                    )
                if attempt >= self._config.publish_max_attempts:
                    inc_counter(
                        "avro_publish_failure_total",
                        topic=topic,
                        subject=subject,
                    )
                    await self._send_to_dlq(
                        source_topic=topic,
                        subject=subject,
                        payload=payload,
                        error_text=str(exc),
                    )
                    raise
                await asyncio.sleep(self._config.publish_retry_backoff_ms / 1000)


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
