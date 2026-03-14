"""Runtime helpers for writing chat/request data into v2 schema."""

from __future__ import annotations

import json
from typing import Any

from chat.avro_publisher import (
    publish_llm_transaction,
    publish_message_created,
    publish_request_recorded,
    publish_request_state_changed,
)
from chat.database import get_database
from chat.feature_flags import flags
from chat.streaming_metrics import inc_counter
from logging_config import get_logger
from runtime.session.adapter import session

logger = get_logger(__name__)


def _conversation_map() -> dict[str, str]:
    data = session.get("conversation_ids") or {}
    if not isinstance(data, dict):
        data = {}
    return data


def _set_conversation_id(asset_symbol: str, conversation_id: str) -> None:
    mapping = _conversation_map()
    mapping[(asset_symbol or "").upper()] = conversation_id
    session.set("conversation_ids", mapping)


def _get_conversation_id(asset_symbol: str) -> str:
    return str(_conversation_map().get((asset_symbol or "").upper(), "") or "")


def _assistant_message_map() -> dict[str, str]:
    data = session.get("assistant_message_ids") or {}
    if not isinstance(data, dict):
        data = {}
    return data


def _set_assistant_message_id(request_id: str, message_id: str) -> None:
    mapping = _assistant_message_map()
    mapping[request_id] = message_id
    session.set("assistant_message_ids", mapping)


def _pop_assistant_message_id(request_id: str) -> str:
    mapping = _assistant_message_map()
    msg_id = str(mapping.pop(request_id, "") or "")
    session.set("assistant_message_ids", mapping)
    return msg_id


def _get_assistant_message_id(request_id: str) -> str:
    return str(_assistant_message_map().get(request_id, "") or "")


async def get_or_create_conversation_id(asset_symbol: str, chat_id: str) -> str:
    symbol = (asset_symbol or "").upper()
    cached = _get_conversation_id(symbol)
    if cached:
        return cached

    workspace_id = str(session.get("workspace_id") or "")
    user_id = str(session.get("user_id") or "")
    db = await get_database()
    if not db:
        return ""

    conversation_id = await db.ensure_v2_conversation(
        workspace_id=workspace_id,
        user_id=user_id,
        asset_symbol=symbol,
        chat_id=chat_id,
    )
    if conversation_id:
        _set_conversation_id(symbol, conversation_id)
    return conversation_id or ""


async def _ensure_request_row(
    *,
    request_id: str,
    conversation_id: str,
    asset_symbol: str,
    request_kind: str = "conversation",
    stage: str = "accepted",
    status: str = "running",
    progress: int = 0,
) -> bool:
    """Guarantee a request row exists before FK-dependent writes."""
    if not request_id:
        return False
    db = await get_database()
    if not db:
        return False
    if not hasattr(db, "upsert_v2_request_state"):
        return True
    try:
        request_uuid = await db.upsert_v2_request_state(
            request_id=request_id,
            conversation_id=conversation_id,
            workspace_id=str(session.get("workspace_id") or ""),
            user_id=str(session.get("user_id") or ""),
            request_kind=request_kind,
            status=status,
            stage=stage,
            progress=progress,
            asset_symbol=(asset_symbol or "").upper(),
        )
        return bool(request_uuid)
    except Exception:
        logger.exception("Failed to bootstrap request row")
        return False


async def persist_user_message(
    *, content: str, asset_symbol: str, chat_id: str, request_id: str
) -> None:
    db = await get_database()
    if not db:
        return
    conversation_id = await get_or_create_conversation_id(asset_symbol, chat_id)
    if not conversation_id:
        return

    linked_request_id: str | None = request_id
    if request_id:
        ensured = await _ensure_request_row(
            request_id=request_id,
            conversation_id=conversation_id,
            asset_symbol=asset_symbol,
            request_kind="conversation",
            stage="accepted",
            status="running",
            progress=0,
        )
        if not ensured:
            inc_counter("db_write_request_fail", stage="bootstrap")
            logger.warning(
                "Request bootstrap failed before user message write; storing without request link",
                extra={"request_id": request_id, "asset": (asset_symbol or "").upper()},
            )
            linked_request_id = None

    try:
        message_id = await db.append_v2_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
            sender_user_id=str(session.get("user_id") or ""),
            request_id=linked_request_id,
            stream_status="created",
            metadata={"source": "client_message"},
        )
        inc_counter("db_write_message_ok")
    except Exception:
        inc_counter("db_write_message_fail")
        raise
    if message_id:
        try:
            await publish_message_created(
                workspace_id=str(session.get("workspace_id") or ""),
                conversation_id=conversation_id,
                message_id=message_id,
                role="user",
                status="visible",
                stream_status="created",
                chat_id=chat_id,
                request_id=linked_request_id,
                sender_user_id=str(session.get("user_id") or "") or None,
                sender_agent_id=None,
                text_preview=content[:500],
                error_text=None,
                parts=[
                    {
                        "ordinal": 1,
                        "type": "text",
                        "body": content,
                        "payload_json": "{}",
                    }
                ],
                metadata={"source": "client_message"},
            )
        except Exception:
            logger.debug("Failed to publish Avro message.created (user)", exc_info=True)

    await _maybe_dual_write_legacy_history(
        role="user",
        content=content,
        asset_symbol=asset_symbol,
        request_id=linked_request_id,
        metadata={"source": "client_message", "v2_conversation_id": conversation_id},
    )


async def start_assistant_message_stream(*, request_id: str) -> str:
    db = await get_database()
    if not db:
        return ""

    asset = session.get("asset")
    symbol = getattr(asset, "symbol", "") if asset else ""
    if not symbol:
        return ""

    from runtime.session.state import get_coin_session

    chat_id = get_coin_session(symbol).chat_id
    conversation_id = await get_or_create_conversation_id(symbol, chat_id)
    if not conversation_id:
        return ""

    linked_request_id: str | None = request_id
    ensured = await _ensure_request_row(
        request_id=request_id,
        conversation_id=conversation_id,
        asset_symbol=symbol,
        request_kind="conversation",
        stage="streaming_start",
        status="streaming",
        progress=5,
    )
    if not ensured:
        inc_counter("db_write_request_fail", stage="bootstrap")
        logger.warning(
            "Request bootstrap failed before assistant stream start; storing without request link",
            extra={"request_id": request_id, "asset": symbol},
        )
        linked_request_id = None

    try:
        message_id = await db.append_v2_message(
            conversation_id=conversation_id,
            role="assistant",
            content="",
            request_id=linked_request_id,
            stream_status="streaming",
            metadata={"source": "message_bus", "streaming": True},
        )
        inc_counter("db_write_message_ok")
    except Exception:
        inc_counter("db_write_message_fail")
        raise
    if message_id:
        _set_assistant_message_id(request_id, message_id)
        try:
            await publish_message_created(
                workspace_id=str(session.get("workspace_id") or ""),
                conversation_id=conversation_id,
                message_id=message_id,
                role="assistant",
                status="visible",
                stream_status="streaming",
                chat_id=chat_id,
                request_id=linked_request_id,
                sender_user_id=None,
                sender_agent_id=None,
                text_preview=None,
                error_text=None,
                parts=[],
                metadata={"source": "message_bus", "streaming": True},
            )
        except Exception:
            logger.debug("Failed to publish Avro message.created (assistant)", exc_info=True)
    return message_id or ""


async def append_assistant_message_chunk(*, request_id: str, chunk: str) -> None:
    db = await get_database()
    if not db:
        return
    msg_id = _get_assistant_message_id(request_id)
    if not msg_id:
        msg_id = await start_assistant_message_stream(request_id=request_id)
    if not msg_id:
        return
    await db.append_v2_message_chunk(message_id=msg_id, chunk=chunk)


async def finalize_assistant_message(*, request_id: str) -> None:
    db = await get_database()
    if not db:
        return
    msg_id = _pop_assistant_message_id(request_id)
    if not msg_id:
        return
    await db.finalize_v2_message(message_id=msg_id, stream_status="complete")


async def fail_assistant_message(*, request_id: str, error_text: str) -> None:
    db = await get_database()
    if not db:
        return
    msg_id = _pop_assistant_message_id(request_id)
    if not msg_id:
        return
    await db.finalize_v2_message(
        message_id=msg_id,
        stream_status="error",
        error_text=error_text,
    )


async def persist_assistant_message(*, content: str, request_id: str | None = None) -> None:
    db = await get_database()
    if not db:
        return

    asset = session.get("asset")
    symbol = getattr(asset, "symbol", "") if asset else ""
    if not symbol:
        return

    from runtime.session.state import get_coin_session

    chat_id = get_coin_session(symbol).chat_id
    conversation_id = await get_or_create_conversation_id(symbol, chat_id)
    if not conversation_id:
        return

    linked_request_id: str | None = request_id
    if request_id:
        ensured = await _ensure_request_row(
            request_id=request_id,
            conversation_id=conversation_id,
            asset_symbol=symbol,
            request_kind="conversation",
            stage="assistant_complete",
            status="running",
            progress=90,
        )
        if not ensured:
            inc_counter("db_write_request_fail", stage="bootstrap")
            linked_request_id = None

    try:
        message_id = await db.append_v2_message(
            conversation_id=conversation_id,
            role="assistant",
            content=content,
            request_id=linked_request_id,
            stream_status="complete",
            metadata={"source": "message_bus"},
        )
        inc_counter("db_write_message_ok")
    except Exception:
        inc_counter("db_write_message_fail")
        raise
    if message_id:
        try:
            await publish_message_created(
                workspace_id=str(session.get("workspace_id") or ""),
                conversation_id=conversation_id,
                message_id=message_id,
                role="assistant",
                status="visible",
                stream_status="complete",
                chat_id=chat_id,
                request_id=linked_request_id,
                sender_user_id=None,
                sender_agent_id=None,
                text_preview=content[:500],
                error_text=None,
                parts=[
                    {
                        "ordinal": 1,
                        "type": "text",
                        "body": content,
                        "payload_json": "{}",
                    }
                ],
                metadata={"source": "message_bus"},
            )
        except Exception:
            logger.debug(
                "Failed to publish Avro message.created (assistant complete)", exc_info=True
            )

    await _maybe_dual_write_legacy_history(
        role="assistant",
        content=content,
        asset_symbol=symbol,
        request_id=linked_request_id,
        metadata={"source": "message_bus", "v2_conversation_id": conversation_id},
    )


async def persist_llm_transaction(
    *,
    request_id: str,
    tokens_in: int,
    tokens_out: int,
    latency_ms: int,
    cost_usd: float,
    model: str,
    provider: str,
) -> None:
    db = await get_database()
    if not db:
        return
    asset = session.get("asset")
    symbol = getattr(asset, "symbol", "") if asset else ""
    if not symbol:
        return
    from runtime.session.state import get_coin_session

    chat_id = get_coin_session(symbol).chat_id
    conversation_id = await get_or_create_conversation_id(symbol, chat_id)
    if not conversation_id:
        return

    ensured = await _ensure_request_row(
        request_id=request_id,
        conversation_id=conversation_id,
        asset_symbol=symbol,
        request_kind="conversation",
        stage="llm_complete",
        status="running",
        progress=95,
    )
    if not ensured:
        inc_counter("db_write_request_fail", stage="bootstrap")
        return

    persisted = await db.append_v2_llm_transaction(
        workspace_id=str(session.get("workspace_id") or ""),
        user_id=str(session.get("user_id") or ""),
        request_id=request_id,
        conversation_id=conversation_id,
        model=model,
        provider=provider,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
    )
    try:
        await publish_llm_transaction(
            workspace_id=str(session.get("workspace_id") or ""),
            conversation_id=conversation_id,
            request_id=request_id,
            user_id=str(session.get("user_id") or "") or None,
            provider=provider,
            model=model,
            status="completed",
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            purpose="user_chat",
            metadata={"persisted_to_db": bool(persisted)},
        )
    except Exception:
        logger.debug("Failed to publish Avro llm.transaction", exc_info=True)


async def persist_request_state(
    *,
    request_id: str,
    request_kind: str,
    stage: str,
    status: str,
    progress: int,
    asset_symbol: str,
) -> None:
    db = await get_database()
    if not db:
        return

    symbol = (asset_symbol or "").upper()
    from runtime.session.state import get_coin_session

    chat_id = get_coin_session(symbol).chat_id if symbol else ""
    conversation_id = await get_or_create_conversation_id(symbol, chat_id)
    if not conversation_id:
        return

    try:
        await db.upsert_v2_request_state(
            request_id=request_id,
            conversation_id=conversation_id,
            workspace_id=str(session.get("workspace_id") or ""),
            user_id=str(session.get("user_id") or ""),
            request_kind=request_kind,
            status=status,
            stage=stage,
            progress=progress,
            asset_symbol=symbol,
        )
        inc_counter("db_write_request_ok")
    except Exception:
        inc_counter("db_write_request_fail")
        raise
    try:
        await publish_request_state_changed(
            workspace_id=str(session.get("workspace_id") or ""),
            conversation_id=conversation_id,
            request_id=request_id,
            chat_id=chat_id,
            user_id=str(session.get("user_id") or "") or None,
            request_kind=request_kind,
            stage=stage,
            status={
                "in_progress": "running",
                "done": "completed",
                "stopped": "cancelled",
            }.get(status, status),
            progress=int(progress),
            asset_symbol=symbol or None,
            context_refs_json=None,
            metadata={"source": "request_emitter"},
        )
    except Exception:
        logger.debug("Failed to publish Avro request.state_changed", exc_info=True)


async def persist_request_record(payload: dict[str, Any], *, asset_symbol: str) -> None:
    db = await get_database()
    if not db:
        return
    request_id = str(payload.get("requestId") or "")
    if not request_id:
        return

    symbol = (asset_symbol or "").upper()
    from runtime.session.state import get_coin_session

    chat_id = get_coin_session(symbol).chat_id if symbol else ""
    conversation_id = await get_or_create_conversation_id(symbol, chat_id)
    if not conversation_id:
        return

    ensured = await _ensure_request_row(
        request_id=request_id,
        conversation_id=conversation_id,
        asset_symbol=symbol,
        request_kind=str(payload.get("requestKind") or "request"),
        stage=str(payload.get("stage") or "recorded"),
        status=str(payload.get("status") or "running"),
        progress=int(payload.get("progress") or 100),
    )
    if not ensured:
        inc_counter("db_write_request_fail", stage="bootstrap")
        logger.warning(
            "Request bootstrap failed before request record write; skipping request record",
            extra={"request_id": request_id, "asset": symbol},
        )
        return

    try:
        await db.append_v2_request_record(
            request_id=request_id,
            conversation_id=conversation_id,
            workspace_id=str(session.get("workspace_id") or ""),
            payload=payload,
        )
        inc_counter("db_write_request_ok")
    except Exception:
        inc_counter("db_write_request_fail")
        raise
    try:
        duration = payload.get("durationMs")
        await publish_request_recorded(
            workspace_id=str(session.get("workspace_id") or ""),
            conversation_id=conversation_id,
            request_id=request_id,
            chat_id=chat_id,
            request_kind=str(payload.get("requestKind") or "") or None,
            asset_symbol=symbol or None,
            status=str(payload.get("status") or "") or None,
            duration_ms=int(duration) if duration is not None else None,
            completion_summary=str(payload.get("completionSummary") or "") or None,
            final_outcome=str(payload.get("finalOutcome") or "") or None,
            record_json=json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
            idempotency_key=str(payload.get("idempotencyKey") or "") or None,
            metadata={"source": "request_record"},
        )
    except Exception:
        logger.debug("Failed to publish Avro request.recorded", exc_info=True)


async def _maybe_dual_write_legacy_history(
    *,
    role: str,
    content: str,
    asset_symbol: str,
    request_id: str | None,
    metadata: dict[str, Any],
) -> None:
    if not flags.is_enabled("legacy_chat_history_dual_write"):
        return
    db = await get_database()
    if not db:
        return

    session_id = str(session.get("server_session_id") or "")
    user_id = str(session.get("user_id") or "")
    if not session_id or not user_id:
        return

    payload = dict(metadata or {})
    if request_id:
        payload["request_id"] = request_id
    try:
        await db.append_message(
            session_id=session_id,
            user_id=user_id,
            asset=(asset_symbol or "").upper(),
            role=role,
            content=content,
            metadata=payload,
        )
    except Exception:
        logger.debug("Legacy chat_history dual-write failed", exc_info=True)
