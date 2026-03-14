"""Hydration — replay widgets and state events on coin switch.

Self-contained replay logic extracted from ``chat/handlers.py`` in Phase 3.
"""

from __future__ import annotations

import hashlib

from chat.handlers.state_emitters import _buffer_state_event
from chat.message_bus import bus
from chat.pipeline import ChatPipeline
from logging_config import get_logger

logger = get_logger(__name__)

# Shared pipeline instance (stateless, safe to share)
chat_pipeline = ChatPipeline()


async def send_coin_state_replay(asset_symbol: str) -> int:
    """Replay ONLY terminal (done/stopped) state events for a coin.

    Phase 4: Intermediate in_progress events are skipped — they would
    appear as false "Building ..." processes on the frontend.
    All replayed events are tagged with ``isHydration: true``.
    """
    symbol = (asset_symbol or "").upper()
    if not symbol:
        return 0
    from runtime.session.state import get_coin_session

    cs = get_coin_session(symbol)
    replayed = 0
    seen: set[tuple[str, str, str, str, str]] = set()
    for ev in list(cs.state_events):
        ev_event = ev.get("event", "state")
        ev_status = ev.get("status", "")
        # Hydration should only replay terminal request lifecycle states.
        # Replaying all historical UI states (credits/profile/setup/etc.)
        # causes noisy duplicates and frontend state churn on reconnect.
        if ev_event not in ("request_state", "process_state"):
            continue
        # Skip intermediate process_state / request_state events
        if ev_event in ("request_state", "process_state") and ev_status not in (
            "done",
            "stopped",
            "",
        ):
            continue
        key = (
            str(ev_event or ""),
            str(ev.get("requestId") or ""),
            str(ev.get("stage") or ""),
            str(ev_status or ""),
            str(ev.get("assetSymbol") or "").upper(),
        )
        if key in seen:
            continue
        seen.add(key)
        payload = dict(ev)
        payload["event"] = str(ev_event or "state")
        payload["isHydration"] = True
        await bus.send_state(payload)
        replayed += 1
    return replayed


async def send_full_hydration(symbol: str) -> int:
    """Replay widgets + state events for a coin — full session restore.

    Returns the total number of items replayed (widgets + events).
    Called after ``restore_coin_context()`` when switching coins.

    Phase 4: All replayed items carry ``isHydration: true`` flag.
    Only terminal state events are replayed (see ``send_coin_state_replay``).
    """
    from runtime.session.state import get_coin_session

    cs = get_coin_session(symbol)
    replayed = 0

    # P1.1: Emit hydration_start so frontend can fence old-coin messages
    await bus.send_state(
        {
            "event": "hydration_start",
            "isHydration": True,
            "assetSymbol": symbol,
        }
    )

    # 0. Replay persisted DB messages first (DB is source of truth).
    try:
        from chat.database import get_database
        from runtime.session.adapter import get_current_sid, session

        db = await get_database()
        sid = get_current_sid()
        workspace_id = str(session.get("workspace_id") or "")
        if db and sid and workspace_id and cs.chat_id and getattr(bus, "_sio", None):
            chat = await db.resolve_v2_chat(workspace_id=workspace_id, chat_id=cs.chat_id)
            if chat and chat.get("id"):
                rows = await db.list_v2_messages_recent(
                    conversation_id=str(chat["id"]),
                    workspace_id=workspace_id,
                    limit=400,
                )
                for m in rows:
                    parts = m.get("parts") or []
                    content = ""
                    for p in parts:
                        if p.get("type") == "text" and p.get("body"):
                            content += str(p.get("body"))
                    if not content:
                        content = str(m.get("text_preview") or "")
                    role = str(m.get("role") or "assistant")
                    author = "user" if role in {"user", "human_participant"} else "assistant"
                    payload = {
                        "id": str(m.get("id") or ""),
                        "chatId": cs.chat_id,
                        "assetSymbol": symbol,
                        "content": content,
                        "createdAt": str(m.get("created_at") or ""),
                        "author": author,
                        "type": "user_message" if author == "user" else "assistant_message",
                        "elements": [],
                        "isHydration": True,
                        "streamStatus": m.get("stream_status"),
                        "errorText": m.get("error_text"),
                    }
                    await bus._sio.emit("new_message", payload, to=sid)
                    replayed += 1
    except Exception:
        logger.debug("DB-first hydration replay failed", exc_info=True)

    # 1. Replay cached widgets from the widget_stack
    # Keep only latest widget per (type, asset) to avoid reconnect storms.
    latest_widgets: list[dict] = []
    seen_widget_keys: set[tuple[str, str]] = set()
    for widget in reversed(cs.widget_stack):
        wtype = str(widget.get("widget_type", "") or "")
        wasset = str(widget.get("asset", symbol) or symbol).upper()
        key = (wtype, wasset)
        if key in seen_widget_keys:
            continue
        seen_widget_keys.add(key)
        latest_widgets.append(widget)

    seen_widgets: set[tuple[str, str, str]] = set()
    for widget in reversed(latest_widgets):
        html = widget.get("html", "")
        wtype = widget.get("widget_type", "")
        wasset = str(widget.get("asset", symbol) or symbol).upper()
        if html:
            html_hash = hashlib.sha1(str(html).encode("utf-8")).hexdigest()
            key = (str(wtype or ""), wasset, html_hash)
            if key in seen_widgets:
                continue
            seen_widgets.add(key)
            await bus.send_widget(html, wtype, wasset)
            replayed += 1

    # 2. Replay state events — only terminal (done/stopped) events
    replayed += await send_coin_state_replay(symbol)

    # 3. Replay persisted request records (G2: survive compaction)
    db_records_replayed = 0
    try:
        from chat.database import get_database
        from runtime.session.adapter import session

        db = await get_database()
        workspace_id = str(session.get("workspace_id") or "")
        if db and workspace_id and cs.chat_id:
            chat = await db.resolve_v2_chat(workspace_id=workspace_id, chat_id=cs.chat_id)
            if chat and chat.get("id"):
                records = await db.list_v2_request_records(
                    conversation_id=str(chat.get("id") or ""),
                    workspace_id=workspace_id,
                    limit=120,
                )
                seen_records: set[str] = set()
                for row in records:
                    payload = row.get("payload") or {}
                    if isinstance(payload, str):
                        continue
                    if not isinstance(payload, dict):
                        continue
                    rid = str(payload.get("requestId") or row.get("request_id") or "")
                    if rid:
                        if rid in seen_records:
                            continue
                        seen_records.add(rid)
                    payload = dict(payload)
                    payload["isHydration"] = True
                    await bus.send_state(payload)
                    db_records_replayed += 1
    except Exception:
        logger.debug("DB-first request record hydration failed", exc_info=True)

    if db_records_replayed == 0:
        seen_records: set[str] = set()
        for record in list(cs.request_records)[-50:]:
            record_asset = str(record.get("assetSymbol") or "").upper()
            if record_asset and record_asset != symbol:
                continue
            rid = str(record.get("requestId") or record.get("idempotencyKey") or "")
            if rid:
                if rid in seen_records:
                    continue
                seen_records.add(rid)
            payload = dict(record)
            payload["isHydration"] = True
            await bus.send_state(payload)
            replayed += 1
    else:
        replayed += db_records_replayed

    # 4. Mark hydration complete
    cs.hydration_state = "full"
    payload = {
        "event": "hydration_complete",
        "isHydration": True,
        "assetSymbol": symbol,
        "widgetCount": len(cs.widget_stack),
        "eventCount": len(cs.state_events),
    }
    _buffer_state_event(symbol, payload)
    await bus.send_state(payload)

    logger.info(
        "Full hydration for %s: %d items replayed",
        symbol,
        replayed,
    )
    return replayed
