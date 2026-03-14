"""Flow & pipeline state emission.

Extracted from ``state_emitters.py`` in Phase 2 architecture split.
Handles: send_flow_state, send_pipeline_summary.
"""

from __future__ import annotations

from datetime import datetime, timezone

from chat.handlers.emitter_common import _buffer_state_event, logger
from chat.message_bus import bus
from runtime.session.bindings import typed_session as ts
from runtime.session.state import save_coin_context


async def send_flow_state(
    flow: str,
    *,
    status: str = "active",
    asset_symbol: str = "",
    context: str = "",
) -> None:
    """Emit active flow state and persist it per coin."""
    resolved_symbol = (asset_symbol or "").upper()
    if not resolved_symbol:
        active_asset = ts.asset
        resolved_symbol = active_asset.symbol if active_asset else ""

    payload = {
        "event": "flow_state",
        "flow": flow,
        "status": status,
        "assetSymbol": resolved_symbol,
        "context": context,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }

    ts.flow_state = payload
    if resolved_symbol:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.flow_state = payload
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist flow state for %s", resolved_symbol)

    _buffer_state_event(resolved_symbol, payload)
    await bus.send_state(payload)


async def send_pipeline_summary(
    *,
    run_id: str,
    scenario: str,
    asset_symbol: str,
    status: str,
    stage_metrics_ms: dict[str, int] | None = None,
    widget_completeness: dict[str, float] | None = None,
    widget_sources: dict[str, str] | None = None,
    error: str | None = None,
    persist: bool = True,
) -> None:
    symbol = (asset_symbol or "").upper()
    payload = {
        "event": "pipeline_run_summary",
        "runId": run_id,
        "scenario": scenario,
        "assetSymbol": symbol,
        "status": status,
        "stageMetricsMs": stage_metrics_ms or {},
        "widgetCompleteness": widget_completeness or {},
        "widgetSources": widget_sources or {},
        "error": error or "",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }

    ts.pipeline_summary = payload
    if persist and symbol:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(symbol)
        cs.append_pipeline_summary(payload)
        try:
            await save_coin_context(symbol)
        except Exception:
            logger.debug("Failed to persist pipeline summary for %s", symbol)

    _buffer_state_event(symbol, payload)
    await bus.send_state(payload)
