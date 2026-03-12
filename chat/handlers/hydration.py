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
    await bus.send_state({
        "event": "hydration_start",
        "isHydration": True,
        "assetSymbol": symbol,
    })

    # 1. Replay queued text messages (cross-coin messages blocked by send_message)
    for msg in cs.message_stack:
        content = msg.get("content", "")
        if content:
            await bus.send_message(content)
            replayed += 1
    # Clear after replay — messages are now delivered
    cs.message_stack = []

    # 2. Replay cached widgets from the widget_stack
    for widget in cs.widget_stack:
        html = widget.get("html", "")
        wtype = widget.get("widget_type", "")
        wasset = widget.get("asset", symbol)
        if html:
            await bus.send_widget(html, wtype, wasset)
            replayed += 1

    # 3. Replay state events — only terminal (done/stopped) events
    replayed += await send_coin_state_replay(symbol)

    # 4. Replay persisted request records (G2: survive compaction)
    for record in cs.request_records:
        payload = dict(record)
        payload["isHydration"] = True
        await bus.send_state(payload)
        replayed += 1

    # 5. Mark hydration complete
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
