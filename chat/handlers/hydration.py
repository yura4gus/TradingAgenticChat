"""Hydration — replay widgets and state events on coin switch.

Self-contained replay logic extracted from ``chat/handlers.py`` in Phase 3.
"""

from __future__ import annotations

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
    for ev in list(cs.state_events):
        ev_event = ev.get("event", "state")
        ev_status = ev.get("status", "")
        # Skip intermediate process_state / request_state events
        if ev_event in ("request_state", "process_state") and ev_status not in (
            "done",
            "stopped",
            "",
        ):
            continue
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
                rows = await db.list_v2_messages(
                    conversation_id=str(chat["id"]),
                    workspace_id=workspace_id,
                    limit=200,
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
    for widget in cs.widget_stack:
        html = widget.get("html", "")
        wtype = widget.get("widget_type", "")
        wasset = widget.get("asset", symbol)
        if html:
            await bus.send_widget(html, wtype, wasset)
            replayed += 1

    # 2. Replay state events — only terminal (done/stopped) events
    replayed += await send_coin_state_replay(symbol)

    # 3. Replay persisted request records (G2: survive compaction)
    for record in cs.request_records:
        payload = dict(record)
        payload["isHydration"] = True
        await bus.send_state(payload)
        replayed += 1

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
