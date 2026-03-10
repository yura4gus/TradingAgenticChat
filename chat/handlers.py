"""Template & widget handlers — all _handle_* functions extracted from app.py.

Each handler takes (asset, profile, params) and renders the appropriate
HTML widget via message bus.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from datetime import datetime, timezone

from agents.base import BaseAgent
from chat.billing import run_billed
from chat.message_bus import bus
from chat.pipeline import ChatPipeline
from chat.session_adapter import session
from chat.session_state import (
    KNOWN_ASSETS,
    credit_manager,
    mcp,
    save_coin_context,
    update_profile,
)
from chat.widget_contracts import validate_widget_payload
from context.snapshot import build_snapshot
from credits.manager import TASK_COSTS
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_btc_analysis_html,
    render_compare_html,
    render_confirm_html,
    render_decision_trace_html,
    render_flow_pressure_html,
    render_idea_card_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_news_html,
    render_onchain_event_html,
    render_orders_status_html,
    render_portfolio_analysis_html,
    render_position_status_html,
    render_quick_stats_html,
    render_risk_warning_html,
    render_setup_card_html,
    render_snapshot_html,
    render_token_onchain_html,
    render_whale_tracker_html,
)

logger = get_logger(__name__)


def _buffer_state_event(asset_symbol: str, payload: dict) -> None:
    symbol = (asset_symbol or "").upper()
    if not symbol:
        return
    try:
        from chat.session_state import get_coin_session

        cs = get_coin_session(symbol)
        cs.buffer_state_event(payload)
        # Keep legacy by_coin dict in sync for backward compatibility
        by_coin = session.get("state_events_by_coin") or {}
        if not isinstance(by_coin, dict):
            by_coin = {}
        by_coin[symbol] = cs.state_events
        session.set("state_events_by_coin", by_coin)
    except Exception:
        logger.debug("Failed to buffer state event for %s", symbol)


async def send_coin_state_replay(asset_symbol: str) -> int:
    """Replay ONLY terminal (done/stopped) state events for a coin.

    Phase 4: Intermediate in_progress events are skipped — they would
    appear as false "Building ..." processes on the frontend.
    All replayed events are tagged with ``isHydration: true``.
    """
    symbol = (asset_symbol or "").upper()
    if not symbol:
        return 0
    from chat.session_state import get_coin_session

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


chat_pipeline = ChatPipeline()


async def send_full_hydration(symbol: str) -> int:
    """Replay widgets + state events for a coin — full session restore.

    Returns the total number of items replayed (widgets + events).
    Called after ``restore_coin_context()`` when switching coins.

    Phase 4: All replayed items carry ``isHydration: true`` flag.
    Only terminal state events are replayed (see ``send_coin_state_replay``).
    """
    from chat.session_state import get_coin_session

    cs = get_coin_session(symbol)
    replayed = 0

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

    # 3. Mark hydration complete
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


# ---------------------------------------------------------------------------
# Unified process layer vocabulary
# ---------------------------------------------------------------------------

STAGE_LABELS = {
    "collecting": "Collecting market context",
    "analyzing": "Analyzing market context",
    "building_dashboard": "Building dashboard widgets",
    "building_mood": "Building market mood",
    "building_flow": "Building flow pressure",
    "building_levels": "Building price levels",
    "building_indicators": "Building indicators",
    "building_whales": "Building whale tracker",
    "building_stats": "Building quick stats",
    "building_snapshot": "Building context snapshot",
    "building_setup": "Building trade setup",
    "building_ideas": "Building trade ideas",
    "building_comparison": "Building comparison",
    "checking_risk": "Checking risk exposure",
    "checking_orders": "Checking active orders",
    "checking_positions": "Checking positions",
    "checking_safety": "Checking token safety",
    "reviewing_trace": "Reviewing decision trace",
    "preparing_plan": "Preparing trade plan",
    "preparing_analysis": "Preparing analysis",
    "preparing_feed": "Preparing global feed",
    "preparing_portfolio": "Preparing portfolio view",
    "preparing_profile": "Preparing profile",
    "finalizing": "Finalizing results",
}

# Handlers that use expanded mode (multi-widget, show steps)
_EXPANDED_KINDS = frozenset(
    {
        "dashboard",
        "analyze",
        "trade_setup",
        "pre_trade",
        "risk_overview",
        "quick_research",
        "daily_alpha",
    }
)

# ---------------------------------------------------------------------------
# HTML widget message helper
# ---------------------------------------------------------------------------


async def send_widget(html: str, widget_type: str = "", asset: str = ""):
    """Send a widget as inline HTML content.

    We render widget HTML directly in message content instead of relying
    only on CustomElement->forId binding, because some runtime/frontend
    combinations may not attach ``forId`` for empty-content messages.
    """
    # Phase 7: Asset context assertion — warn if widget asset doesn't match active session
    resolved_asset = (asset or "").upper()
    if resolved_asset:
        active_asset: Asset | None = session.get("asset")
        active_symbol = active_asset.symbol if active_asset else ""
        if active_symbol and resolved_asset != active_symbol:
            logger.warning(
                "Asset mismatch in send_widget: widget=%s active=%s type=%s",
                resolved_asset,
                active_symbol,
                widget_type,
                extra={
                    "event": "asset_mismatch_widget",
                    "widget_asset": resolved_asset,
                    "active_asset": active_symbol,
                    "widget_type": widget_type,
                },
            )

    logger.info(
        "Widget rendered",
        extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
    )

    # Track in CoinSession widget_stack for hydration on coin switch
    resolved_asset = (asset or "").upper()
    if resolved_asset:
        try:
            from chat.session_state import get_coin_session

            cs = get_coin_session(resolved_asset)
            cs.append_widget(
                {
                    "html": html,
                    "widget_type": widget_type,
                    "asset": resolved_asset,
                }
            )
        except Exception:
            logger.debug("Failed to track widget in CoinSession for %s", resolved_asset)

    await bus.send_widget(html, widget_type, resolved_asset)


def _guard_request_asset(request_id: str, asset_symbol: str) -> str:
    """Pin request->asset mapping and prevent cross-session bleed."""
    rid = (request_id or "").strip()
    symbol = (asset_symbol or "").upper().strip()
    if not rid:
        return symbol

    request_asset_map = session.get("request_asset_map", {}) or {}
    mapped = str(request_asset_map.get(rid, "")).upper().strip()

    if mapped and symbol and mapped != symbol:
        logger.warning(
            "Cross-session bleed prevented",
            extra={
                "event": "request_asset_guard",
                "request_id": rid,
                "mapped_asset": mapped,
                "incoming_asset": symbol,
            },
        )
        return mapped

    if mapped:
        return mapped

    if symbol:
        request_asset_map[rid] = symbol
        session.set("request_asset_map", request_asset_map)
    return symbol


async def send_request_state(
    stage: str,
    *,
    status: str = "in_progress",
    progress: int = 0,
    request_kind: str = "",
    request_id: str = "",
    asset_symbol: str = "",
    mode: str = "",
) -> None:
    """Emit request progress state via hidden tool step payload."""
    resolved_symbol = (asset_symbol or "").upper()
    request_asset_map = session.get("request_asset_map", {}) or {}

    if request_id and not resolved_symbol:
        resolved_symbol = str(request_asset_map.get(request_id, "")).upper()
    if not resolved_symbol:
        active_asset: Asset | None = session.get("asset")
        resolved_symbol = active_asset.symbol if active_asset else ""
    resolved_symbol = _guard_request_asset(request_id, resolved_symbol)

    # --- Phase 1: Completion Gate ---
    if resolved_symbol and request_id:
        from chat.session_state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        # Register new request as active
        if status == "in_progress" and cs.active_request_id != request_id:
            if cs.active_request_id is None or cs.completion_state == "done":
                cs.start_request(request_id)
        # Gate: block emits for completed requests
        if not cs.is_request_active(request_id) and status != "done":
            logger.debug(
                "Completion gate blocked emit for finished request %s (active=%s)",
                request_id,
                cs.active_request_id,
            )
            return

    now_iso = datetime.now(timezone.utc).isoformat()
    prev_request_state = session.get("request_state") or {}
    same_request = prev_request_state.get("requestId") == request_id
    created_at = prev_request_state.get("createdAt") if same_request else now_iso

    request_state = {
        "requestId": request_id,
        "requestKind": request_kind,
        "stage": stage,
        "status": status,
        "progress": max(0, min(100, progress)),
        "assetSymbol": resolved_symbol,
        "createdAt": created_at,
        "updatedAt": now_iso,
    }
    session.set("request_state", request_state)
    if resolved_symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.request_state = request_state
        # Keep legacy by_coin dict in sync
        by_coin = session.get("request_states_by_coin", {}) or {}
        by_coin[resolved_symbol] = request_state
        session.set("request_states_by_coin", by_coin)

    resolved_mode = mode or ("expanded" if request_kind in _EXPANDED_KINDS else "compact")

    # --- Phase 1: Complete request on terminal status ---
    if resolved_symbol and request_id and status in ("done", "stopped"):
        from chat.session_state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.complete_request(request_id)

    # Only persist coin context on terminal status changes to avoid
    # expensive save_coin_context calls on every progress update.
    if resolved_symbol and status in ("done", "stopped"):
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist coin context for %s", resolved_symbol)
    payload = {
        "event": "request_state",
        "stage": stage,
        "status": status,
        "progress": max(0, min(100, progress)),
        "requestKind": request_kind,
        "requestId": request_id,
        "assetSymbol": resolved_symbol,
        "mode": resolved_mode,
    }
    _buffer_state_event(resolved_symbol, payload)
    await bus.send_state(payload)

    await send_process_state(
        request_id=request_id,
        request_kind=request_kind,
        stage=stage,
        status=status,
        progress=max(0, min(100, progress)),
        asset_symbol=resolved_symbol,
    )


_PROCESS_STANDARD: dict[str, dict[str, object]] = {
    "dashboard": {
        "task": "Building Dashboard for {asset}",
        "steps": [
            "Collecting market context",
            "Checking price action",
            "Scanning whale activity",
            "Building dashboard widgets",
            "Preparing final summary",
        ],
        "widgets": [
            "gathering market snapshot",
            "building mood widget",
            "building whale widget",
            "building flow widget",
            "preparing summary",
        ],
    },
    "analyze": {
        "task": "Analyzing {asset} on 4H",
        "steps": [
            "Collecting market context",
            "Checking price action",
            "Checking on-chain signals",
            "Reviewing market mood",
            "Preparing final summary",
        ],
        "widgets": ["gathering market snapshot", "preparing summary"],
    },
    "trade_setup": {
        "task": "Preparing Trend Setup for {asset}",
        "steps": [
            "Collecting market context",
            "Analyzing trend",
            "Checking risk",
            "Building setup widget",
            "Preparing execution logic",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "sentiment": {
        "task": "Analyzing Market Mood for {asset}",
        "steps": ["Collecting market context", "Reviewing market mood", "Building mood widget"],
        "widgets": ["building mood widget", "preparing summary"],
    },
    "whale_tracker": {
        "task": "Checking Whale Activity for {asset}",
        "steps": [
            "Collecting market context",
            "Checking on-chain signals",
            "Building whale widget",
        ],
        "widgets": ["building whale widget", "preparing summary"],
    },
    "trade_ideas": {
        "task": "Generating Trade Ideas for {asset}",
        "steps": ["Collecting market context", "Analyzing trend", "Building setup widget"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "token_safety": {
        "task": "Checking Safety for {asset}",
        "steps": [
            "Collecting market context",
            "Checking on-chain signals",
            "Building safety widget",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "narrative": {
        "task": "Scanning Narratives for {asset}",
        "steps": ["Collecting market context", "Scanning market flows", "Building flow widget"],
        "widgets": ["building flow widget", "preparing summary"],
    },
    "portfolio": {
        "task": "Reviewing Portfolio",
        "steps": ["Collecting market context", "Checking risk", "Building setup widget"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "rebalance": {
        "task": "Preparing Rebalance",
        "steps": ["Collecting market context", "Checking risk", "Preparing summary"],
        "widgets": ["preparing summary"],
    },
    "profiling": {
        "task": "Updating Profile",
        "steps": ["Reviewing previous context", "Building setup widget", "Preparing summary"],
        "widgets": ["preparing summary"],
    },
    "orders": {
        "task": "Checking Orders for {asset}",
        "steps": [
            "Collecting execution context",
            "Checking order state",
            "Preparing order summary",
        ],
        "widgets": ["preparing summary"],
    },
    "status": {
        "task": "Reviewing Positions for {asset}",
        "steps": [
            "Collecting execution context",
            "Checking position state",
            "Preparing status summary",
        ],
        "widgets": ["preparing summary"],
    },
    "execution": {
        "task": "Preparing Execution Logic for {asset}",
        "steps": ["Checking risk", "Submitting execution", "Building execution widgets"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "modify_setup": {
        "task": "Updating Setup for {asset}",
        "steps": [
            "Reviewing previous context",
            "Applying setup changes",
            "Preparing setup summary",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "follow_up": {
        "task": "Interpreting Previous Context",
        "steps": ["Reviewing previous context", "Interpreting widget", "Summarizing signal"],
        "widgets": ["preparing summary"],
    },
}


def _process_compact_status(stage: str) -> str:
    s = stage.lower()
    if "whale" in s:
        return "Checking whale activity"
    if "context" in s or "snapshot" in s:
        return "Collecting market context"
    if "mood" in s:
        return "Reviewing market mood"
    if "flow" in s:
        return "Scanning market flows"
    if "risk" in s:
        return "Checking risk"
    if "setup" in s:
        return "Building setup widget"
    if "dashboard" in s:
        return "Building dashboard"
    if "summary" in s or "ready" in s:
        return "Preparing final summary"
    if "execution" in s or "orders" in s:
        return "Preparing execution logic"
    return stage or "Analyzing"


def _process_task_header(request_kind: str, asset_symbol: str) -> str:
    from chat.session_state import DEFAULT_ASSET_SYMBOL

    asset = (asset_symbol or DEFAULT_ASSET_SYMBOL).upper()
    spec = _PROCESS_STANDARD.get(request_kind or "", {})
    task = str(spec.get("task", "Processing {asset}"))
    return task.format(asset=asset)


def _process_steps(request_kind: str, fallback_stages: list[str]) -> list[str]:
    spec = _PROCESS_STANDARD.get(request_kind or "", {})
    steps = spec.get("steps")
    if isinstance(steps, list) and steps:
        return [str(s) for s in steps]
    if fallback_stages:
        return fallback_stages
    return ["Collecting context", "Building widgets", "Preparing summary"]


def _process_widget_states(request_kind: str, seen_stages: list[str]) -> list[str]:
    spec = _PROCESS_STANDARD.get(request_kind or "", {})
    base = [str(w) for w in spec.get("widgets", []) if str(w)]
    dynamic: list[str] = []
    for stage in seen_stages:
        s = stage.lower()
        if ("snapshot" in s or "context" in s) and "gathering market snapshot" not in dynamic:
            dynamic.append("gathering market snapshot")
        if "mood" in s and "building mood widget" not in dynamic:
            dynamic.append("building mood widget")
        if "whale" in s and "building whale widget" not in dynamic:
            dynamic.append("building whale widget")
        if "flow" in s and "building flow widget" not in dynamic:
            dynamic.append("building flow widget")
        if ("setup" in s or "confirm" in s) and "building setup widget" not in dynamic:
            dynamic.append("building setup widget")
        if ("summary" in s or "ready" in s) and "preparing summary" not in dynamic:
            dynamic.append("preparing summary")
    merged: list[str] = []
    for item in [*base, *dynamic]:
        if item not in merged:
            merged.append(item)
    return merged


async def send_process_state(
    *,
    request_id: str,
    request_kind: str,
    stage: str,
    status: str,
    progress: int,
    asset_symbol: str,
) -> None:
    if not request_id:
        return

    asset_symbol = _guard_request_asset(request_id, asset_symbol)

    # --- Phase 1: Completion Gate for process_state ---
    if asset_symbol and request_id:
        from chat.session_state import get_coin_session

        cs = get_coin_session(asset_symbol)
        if not cs.is_request_active(request_id) and status != "done":
            logger.debug(
                "Completion gate blocked process_state for %s", request_id
            )
            return

    # --- Phase 2: Per-coin process traces ---
    if asset_symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(asset_symbol)
        traces = cs.process_traces
    else:
        traces = session.get("process_trace_map", {}) or {}
    trace = traces.get(request_id, {"stages": [], "requestKind": request_kind})
    stages = [str(s) for s in trace.get("stages", []) if str(s)]
    if stage and stage not in stages:
        stages.append(stage)

    normalized_kind = (
        request_kind or str(trace.get("requestKind", "request"))
    ).strip() or "request"
    task_header = _process_task_header(normalized_kind, asset_symbol)
    compact = _process_compact_status(stage)
    expanded = _process_steps(normalized_kind, stages)
    widget_states = _process_widget_states(normalized_kind, stages)

    llm_compact = ""
    if mcp.has_llm_research and stage:
        cache = session.get("process_llm_compact_cache", {}) or {}
        cache_key = f"{request_id}:{stage.strip().lower()}"
        llm_compact = str(cache.get(cache_key, "")).strip()
        if not llm_compact:
            try:
                llm_compact = await asyncio.wait_for(
                    mcp.generate_process_update(
                        request_kind=normalized_kind,
                        asset=asset_symbol or "",
                        current_stage=stage,
                        recent_stages=stages,
                    ),
                    timeout=1.2,
                )
            except Exception:
                llm_compact = ""
            if llm_compact:
                cache[cache_key] = llm_compact
                if len(cache) > 200:
                    oldest = next(iter(cache.keys()))
                    cache.pop(oldest, None)
                session.set("process_llm_compact_cache", cache)

    if llm_compact:
        compact = llm_compact

    final_completion: list[str] = []
    if status == "done":
        final_completion.append(f"{task_header} ready")
        if widget_states:
            final_completion.append(f"{len(widget_states)} widget states built")
        final_completion.append(compact)

    traces[request_id] = {
        "requestKind": normalized_kind,
        "stages": stages,
        "status": status,
        "progress": progress,
        "assetSymbol": asset_symbol,
        "taskHeader": task_header,
    }
    # Persist traces per-coin (Phase 2) with session fallback
    if asset_symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(asset_symbol)
        cs.process_traces = traces
    else:
        session.set("process_trace_map", traces)

    payload = {
        "event": "process_state",
        "requestId": request_id,
        "requestKind": normalized_kind,
        "status": status,
        "progress": progress,
        "assetSymbol": asset_symbol,
        "stage": stage,
        "taskHeader": task_header,
        "compactStatus": compact,
        "contextLine": f"Context: {asset_symbol or 'market'} pipeline",
        "expandedSteps": expanded,
        "widgetAssemblyStates": widget_states,
        "finalCompletion": final_completion,
    }
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)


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
        active_asset: Asset | None = session.get("asset")
        resolved_symbol = active_asset.symbol if active_asset else ""

    payload = {
        "event": "flow_state",
        "flow": flow,
        "status": status,
        "assetSymbol": resolved_symbol,
        "context": context,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }

    session.set("flow_state", payload)
    if resolved_symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.flow_state = payload
        # Keep legacy by_coin dict in sync
        by_coin = session.get("flow_states_by_coin", {}) or {}
        by_coin[resolved_symbol] = payload
        session.set("flow_states_by_coin", by_coin)
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist flow state for %s", resolved_symbol)

    _buffer_state_event(resolved_symbol, payload)
    await bus.send_state(payload)


def _widget_sources(payloads: dict[str, object]) -> dict[str, str]:
    """Extract data source label for each widget payload."""
    result: dict[str, str] = {}
    for key, payload in payloads.items():
        src = ""
        if hasattr(payload, "meta") and hasattr(payload.meta, "data_source"):
            src = payload.meta.data_source or ""
        if not src and hasattr(payload, "__dict__"):
            # Check for nested data_source field
            src = getattr(payload, "data_source", "")
        result[key] = src or "unknown"
    return result


def _widget_completeness(payloads: dict[str, object]) -> dict[str, float]:
    result: dict[str, float] = {}
    for key, payload in payloads.items():
        if hasattr(payload, "model_dump"):
            data = payload.model_dump()
        elif isinstance(payload, dict):
            data = payload
        elif hasattr(payload, "__dict__"):
            data = vars(payload)
        else:
            result[key] = 1.0
            continue

        if not isinstance(data, dict) or not data:
            result[key] = 0.0
            continue

        total = 0
        filled = 0
        for value in data.values():
            total += 1
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            if isinstance(value, (list, dict)) and len(value) == 0:
                continue
            filled += 1
        result[key] = round(filled / max(1, total), 3)
    return result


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

    session.set("pipeline_summary", payload)
    if persist and symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(symbol)
        cs.append_pipeline_summary(payload)
        # Keep legacy by_coin dict in sync
        by_coin = session.get("pipeline_summaries_by_coin", {}) or {}
        by_coin[symbol] = cs.pipeline_summaries
        session.set("pipeline_summaries_by_coin", by_coin)
        try:
            await save_coin_context(symbol)
        except Exception:
            logger.debug("Failed to persist pipeline summary for %s", symbol)

    _buffer_state_event(symbol, payload)
    await bus.send_state(payload)


def _request_meta(params: dict | None, fallback_kind: str) -> tuple[str, str]:
    source = params or {}
    request_id = str(source.get("__request_id", "")).strip() or uuid.uuid4().hex[:10]
    request_kind = str(source.get("__request_kind", "")).strip() or fallback_kind
    asset_symbol = str(source.get("__asset_symbol", "")).strip().upper()
    if request_id and asset_symbol:
        request_asset_map = session.get("request_asset_map", {}) or {}
        request_asset_map[request_id] = asset_symbol
        session.set("request_asset_map", request_asset_map)
    return request_id, request_kind


async def send_credits_state(profile: UserProfile) -> None:
    """Emit credits state for static frontend counter."""
    active_asset: Asset | None = session.get("asset")
    resolved_symbol = active_asset.symbol if active_asset else ""
    limit = credit_manager.get_daily_limit(profile)
    command_costs = {
        "dashboard": 0,
        "market mood": int(TASK_COSTS.get("sentiment", TASK_COSTS["quick_qa"]).value),
        "feed": 0,
        "today's alpha": int(TASK_COSTS.get("daily_alpha", TASK_COSTS["SETUP"]).value),
        "ideas": int(TASK_COSTS.get("quick_qa", TASK_COSTS["MARKET_MOOD"]).value),
        "plan": int(TASK_COSTS["trade_plan"].value),
        "analyze": int(TASK_COSTS["analyze"].value),
        "orders": 0,
        "status": 0,
    }
    payload = {
        "event": "credits_state",
        "balance": profile.credits_balance,
        "dailyLimit": limit,
        "status": credit_manager.render_credits_status(profile),
        "tier": profile.subscription_tier.value,
        "commandCosts": command_costs,
    }
    _buffer_state_event(resolved_symbol, payload)
    await bus.send_state(payload)


async def send_asset_state(asset: Asset) -> None:
    """Emit active server-side asset context for frontend debug/status UI."""
    payload = {
        "event": "asset_state",
        "symbol": asset.symbol,
        "pair": asset.pair,
        "name": asset.name,
    }
    await bus.send_state(payload)


async def send_setup_state(asset_symbol: str = "") -> None:
    """Emit state for all known trade setups in current session."""
    setups = session.get("trade_setups", {})
    resolved_symbol = (asset_symbol or "").upper()
    if not resolved_symbol:
        active_asset: Asset | None = session.get("asset")
        resolved_symbol = active_asset.symbol if active_asset else ""
    compact = []
    for setup in setups.values():
        setup_asset = str(setup.get("asset", "")).upper()
        if resolved_symbol and setup_asset and setup_asset != resolved_symbol:
            continue
        plan_data = setup.get("planData") or {}
        entries = plan_data.get("entries") or []
        take_profits = plan_data.get("take_profits") or []
        first_entry = entries[0] if entries else {}
        first_tp = take_profits[0] if take_profits else {}
        compact.append(
            {
                "planId": setup.get("planId"),
                "asset": setup.get("asset"),
                "status": setup.get("status"),
                "side": setup.get("side"),
                "timeframe": setup.get("timeframe") or plan_data.get("timeframe"),
                "entry": setup.get("entry") or first_entry.get("price"),
                "target": setup.get("target") or first_tp.get("price"),
                "stop": setup.get("stop") or plan_data.get("stop_loss"),
                "riskPct": setup.get("riskPct") or plan_data.get("allocation_pct"),
                "expectedRr": setup.get("expectedRr") or plan_data.get("expected_rr"),
                "executionStatus": setup.get("executionStatus", "pending"),
                "confirmed": bool(setup.get("confirmed", False)),
                "executed": bool(setup.get("executed", False)),
                "positionId": setup.get("positionId"),
                "createdAt": setup.get("createdAt"),
                "updatedAt": setup.get("updatedAt"),
            }
        )
    payload = {
        "event": "setup_state",
        "assetSymbol": resolved_symbol,
        "setups": compact,
    }

    if resolved_symbol:
        from chat.session_state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.setup_state = payload
        # Keep legacy by_coin dict in sync
        by_coin = session.get("setup_states_by_coin", {}) or {}
        by_coin[resolved_symbol] = payload
        session.set("setup_states_by_coin", by_coin)
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist setup state for %s", resolved_symbol)

    await bus.send_state(payload)


async def send_profile_state(profile: UserProfile) -> None:
    """Emit compact user profile metadata for frontend settings menu."""
    payload = {
        "event": "profile_state",
        "style": profile.style.value,
        "riskProfile": profile.risk_profile.value,
        "goals": [g.value for g in profile.goals],
        "subscriptionTier": profile.subscription_tier.value,
    }
    await bus.send_state(payload)


async def send_llm_state() -> None:
    """Emit active LLM provider/model metadata for frontend settings panel."""
    agent: BaseAgent | None = session.get("trade_agent")
    provider = (getattr(agent, "provider_name", "") or "unknown").strip() or "unknown"
    model = (getattr(agent, "model_id", "") or "unknown").strip() or "unknown"
    payload = {
        "event": "llm_state",
        "provider": provider,
        "model": model,
        "available": ["Claude", "Qwen", "Demo"],
        "hint": "Set LLM_PROVIDER env var to switch (auto/claude/qwen/demo)",
    }
    await bus.send_state(payload)


class WidgetBatch:
    """Collect multiple widgets and send them in a single assistant message."""

    def __init__(self) -> None:
        self._widgets: list[tuple[str, str, str]] = []  # (html, widget_type, asset)
        self._lines: list[str] = []

    def add_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        logger.info(
            "Widget rendered",
            extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
        )
        self._widgets.append((html, widget_type, asset))

    def add_note(self, text: str) -> None:
        self._lines.append(text)

    async def send(self, *, actions: list[dict] | None = None) -> None:
        for html, widget_type, asset in self._widgets:
            await bus.send_widget(html, widget_type, asset)
        content = "\n\n".join(self._lines)
        if actions:
            await bus.ask_action(content, actions)
        elif content:
            await bus.send_message(content)


# ---------------------------------------------------------------------------
# Credit check helper
# ---------------------------------------------------------------------------


async def check_credits(profile: UserProfile, task_type: str) -> bool:
    """Check if user can afford a task, show prompt if not."""
    if not credit_manager.can_afford(profile, task_type):
        await bus.send_message(credit_manager.render_exhausted_prompt(profile))
        return False
    return True


# ---------------------------------------------------------------------------
# Template handlers — using HTML widgets
# ---------------------------------------------------------------------------


async def handle_sentiment(asset: Asset, profile: UserProfile, params: dict):
    """Template: sentiment / market mood."""
    request_id, request_kind = _request_meta(params, "sentiment")
    token = params.get("token", asset.symbol).upper()
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )

    await bus.send_step_output("Market Mood", f"Fetching sentiment for {token}...")
    card = await mcp.get_market_mood(token)

    await send_request_state(
        STAGE_LABELS["building_mood"],
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )
    html = render_market_mood_html(card)
    await send_request_state(
        "Building mood widget",
        progress=75,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )
    await send_widget(html, "MARKET_MOOD", token)

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("MARKET_MOOD", token, card.model_dump())
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Market mood ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )


async def handle_whale_tracker(asset: Asset, profile: UserProfile, params: dict):
    """Template: whale tracker."""
    request_id, request_kind = _request_meta(params, "whale_tracker")
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await bus.send_step_output("Whale Tracker", f"Tracking whales for {asset.symbol}...")
    card = await mcp.get_whale_tracker(asset.symbol)

    await send_request_state(
        STAGE_LABELS["building_whales"],
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    html = render_whale_tracker_html(card)
    await send_request_state(
        "Building whale widget",
        progress=75,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "WHALE_TRACKER", asset.symbol)

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("WHALE_TRACKER", asset.symbol, card.model_dump())
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Whale tracker ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_token_safety(asset: Asset, profile: UserProfile, params: dict):
    """Template: is $TOKEN safe?"""
    request_id, request_kind = _request_meta(params, "token_safety")
    token = params.get("token", asset.symbol).upper()
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )

    await bus.send_step_output("Token Onchain", f"Running on-chain analysis for {token}...")
    card = await mcp.get_token_onchain(token)

    await send_request_state(
        STAGE_LABELS["checking_safety"],
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )

    batch = WidgetBatch()
    html = render_token_onchain_html(card)
    await send_request_state(
        "Building safety widget",
        progress=74,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )
    batch.add_widget(html, "TOKEN_ONCHAIN", token)

    actions: list[dict] = []
    if card.safety_score >= 70:
        batch.add_note(
            f"Safety score: **{card.safety_score}/100** — looks reasonable. "
            f"Want a trade setup for {token}?"
        )
        actions = [
            {
                "name": "quick_action",
                "label": "Generate Setup",
                "payload": {"value": "daily_alpha"},
            }
        ]
    elif card.safety_score < 50:
        batch.add_note(
            f"Safety score: **{card.safety_score}/100** — proceed with caution. "
            "Multiple risk flags detected."
        )

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("TOKEN_ONCHAIN", token, card.model_dump())
        if summary:
            batch.add_note(summary)

    await batch.send(actions=actions)
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )

    await send_request_state(
        "Token safety ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=token,
    )


async def handle_daily_alpha(asset: Asset, profile: UserProfile, params: dict):
    """Template: today's alpha / daily brief."""
    request_id, request_kind = _request_meta(params, "daily_alpha")
    await send_request_state(
        "Building market mood",
        progress=45,
        request_kind=request_kind,
        request_id=request_id,
    )
    await bus.send_step_output("Market Mood", "Fetching market mood...")
    mood_card = await mcp.get_market_mood(asset.symbol)
    await send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", asset.symbol)

    await send_request_state(
        "Building trade setup",
        progress=70,
        request_kind=request_kind,
        request_id=request_id,
    )

    await handle_trade_plan(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": "trade_setup"},
    )


async def handle_narrative(asset: Asset, profile: UserProfile, params: dict):
    """Template: narrative pulse."""
    request_id, request_kind = _request_meta(params, "narrative")
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await bus.send_step_output("Narrative Pulse", "Scanning narratives...")
    card = await mcp.get_narrative_pulse()

    await send_request_state(
        "Building narrative pulse",
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    html = render_narrative_pulse_html(card)
    await send_request_state(
        "Building narrative widget",
        progress=80,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "NARRATIVE_PULSE")

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("NARRATIVE_PULSE", asset.symbol, card.model_dump())
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Narrative pulse ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_portfolio_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: analyze my portfolio."""
    request_id, request_kind = _request_meta(params, "portfolio_analysis")
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await bus.send_step_output("Portfolio Analysis", "Analyzing portfolio...")
    card = await mcp.get_portfolio_analysis(profile.user_id)

    await send_request_state(
        STAGE_LABELS["preparing_portfolio"],
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
    )
    batch = WidgetBatch()
    html = render_portfolio_analysis_html(card)
    await send_request_state(
        "Building portfolio widget",
        progress=78,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    batch.add_widget(html, "PORTFOLIO_ANALYSIS")

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("PORTFOLIO_ANALYSIS", "PORTFOLIO", card.model_dump())
        if summary:
            batch.add_note(summary)

    actions: list[dict] = []
    if card.rebalance_suggestions:
        batch.add_note("Want to execute the suggested rebalance?")
        actions = [
            {
                "name": "quick_action",
                "label": "Execute Rebalance",
                "payload": {"value": "rebalance"},
            },
            {"name": "dismiss", "label": "Not now", "payload": {"value": "dismiss"}},
        ]

    await batch.send(actions=actions)
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await send_request_state(
        "Portfolio ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_rebalance(asset: Asset, profile: UserProfile, params: dict):
    """Template: rebalance portfolio."""
    request_id, request_kind = _request_meta(params, "rebalance")
    await send_request_state(
        "Preparing rebalance",
        progress=35,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await handle_portfolio_analysis(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": request_kind},
    )
    await bus.send_message("Rebalance execution via OKX DEX — coming in next release.")
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_btc_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: comprehensive asset analysis."""
    request_id, request_kind = _request_meta(params, "analyze")
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_request_state(
        STAGE_LABELS["collecting"],
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=symbol,
    )

    await bus.send_step_output(
        f"{symbol} Analysis", f"Building comprehensive analysis for {symbol}..."
    )
    card = await mcp.get_btc_analysis(symbol)

    await send_request_state(
        STAGE_LABELS["preparing_analysis"],
        progress=60,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=symbol,
    )
    html = render_btc_analysis_html(card)
    await send_request_state(
        "Building analysis widget",
        progress=78,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=symbol,
    )
    await send_widget(html, "BTC_ANALYSIS", symbol)

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("BTC_ANALYSIS", symbol, card.model_dump())
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=symbol,
    )


async def handle_trade_ideas(asset: Asset, profile: UserProfile = None, params: dict = None):
    """Show AI-generated trade ideas."""
    request_id, request_kind = _request_meta(params, "trade_ideas")
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    idea = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI generating trade ideas",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.idea_card import IdeaData

        data = await mcp._llm_research.generate_widget_data(
            "IDEA_CARD",
            symbol,
            WIDGET_SCHEMAS["IDEA_CARD"],
            f"Generate a realistic trade idea for {symbol} based on current market conditions.",
        )
        if data:
            try:
                idea = IdeaData(**data)
            except Exception:
                pass

    # Fallback to mock
    if idea is None:
        mock = MockScenarios(asset=symbol)
        idea = mock.idea_data()

    html = render_idea_card_html(idea)
    batch = WidgetBatch()
    batch.add_widget(html, "IDEA_CARD", symbol)

    # Generate LLM summary if available
    summary = ""
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("IDEA_CARD", symbol, idea.__dict__)
    batch.add_note(summary or "Like this idea? Generate a full setup with risk management.")

    await batch.send(
        actions=[
            {
                "name": "quick_action",
                "label": "Generate Setup",
                "payload": {"value": "daily_alpha"},
            },
            {"name": "dismiss", "label": "Skip", "payload": {"value": "dismiss"}},
        ]
    )
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_compare(asset: Asset = None, profile: UserProfile = None, params: dict = None):
    """Show side-by-side asset comparison."""
    request_id, request_kind = _request_meta(params, "compare")
    symbol = asset.symbol if isinstance(asset, Asset) else (asset or "ETH")
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    data = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI comparing assets",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.compare import CompareAsset, CompareData

        raw = await mcp._llm_research.generate_widget_data(
            "COMPARE",
            symbol,
            WIDGET_SCHEMAS["COMPARE"],
            f"Compare {symbol} with its natural peer. Use realistic market data.",
        )
        if raw:
            try:
                data = CompareData(
                    asset_a=CompareAsset(**raw["asset_a"]),
                    asset_b=CompareAsset(**raw["asset_b"]),
                    conclusion=raw.get("conclusion", ""),
                    better_for_style=raw.get("better_for_style", {}),
                )
            except Exception:
                pass

    # Fallback to mock
    if data is None:
        mock = MockScenarios(asset=symbol)
        data = mock.compare_data()

    html = render_compare_html(data)
    await send_widget(html, "COMPARE", symbol)

    # Generate LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("COMPARE", symbol, {"conclusion": data.conclusion})
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_risk_warning(asset, profile: UserProfile = None, params: dict = None):
    """Show risk warnings for current positions."""
    request_id, request_kind = _request_meta(params, "risk")
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    warning = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI analyzing risk",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.risk_warning import RiskWarningData

        raw = await mcp._llm_research.generate_widget_data(
            "RISK_WARNING",
            symbol,
            WIDGET_SCHEMAS["RISK_WARNING"],
            f"Generate realistic risk warnings for {symbol} based on current market conditions.",
        )
        if raw:
            try:
                warning = RiskWarningData(**raw)
            except Exception:
                pass

    # Fallback to mock
    if warning is None:
        mock = MockScenarios(asset=symbol)
        warning = mock.risk_warning()

    warning = validate_widget_payload("RISK_WARNING", warning)
    html = render_risk_warning_html(warning)
    await send_widget(html, "RISK_WARNING", symbol)

    # Generate LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("RISK_WARNING", symbol, warning.__dict__)
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_decision_trace(asset, profile: UserProfile = None, params: dict = None):
    """Show decision audit trace."""
    request_id, request_kind = _request_meta(params, "audit")
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    trace = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI building decision trace",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.decision_trace import DecisionTraceData, TraceSignal

        raw = await mcp._llm_research.generate_widget_data(
            "DECISION_TRACE",
            symbol,
            WIDGET_SCHEMAS["DECISION_TRACE"],
            f"Generate a realistic decision audit trace for {symbol}. "
            "Show what signals an AI trading agent would use to make a decision.",
        )
        if raw:
            try:
                signals = [TraceSignal(**s) for s in raw.get("signals", [])]
                trace = DecisionTraceData(
                    asset=raw.get("asset", symbol),
                    decision=raw.get("decision", "HOLD"),
                    confidence=raw.get("confidence", 50),
                    signals=signals,
                    critical_factors=raw.get("critical_factors", []),
                    risk_flags=raw.get("risk_flags", []),
                    plan_id=raw.get("plan_id", ""),
                )
            except Exception:
                pass

    # Fallback to mock
    if trace is None:
        mock = MockScenarios(asset=symbol)
        trace = mock.decision_trace()

    trace = validate_widget_payload("DECISION_TRACE", trace)
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", symbol)

    # Generate LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary("DECISION_TRACE", symbol, trace.__dict__)
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_orders_status(asset, profile: UserProfile = None, params: dict = None):
    """Show orders status."""
    request_id, request_kind = _request_meta(params, "orders")
    asset_sym = asset.symbol if isinstance(asset, Asset) else str(asset)
    symbol = asset.symbol if isinstance(asset, Asset) else asset
    await send_flow_state(
        "orders_flow",
        asset_symbol=asset_sym,
        context="checking active orders",
    )
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )

    orders = None
    # Try LLM research
    if mcp.has_llm_research:
        await send_request_state(
            "AI checking orders",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.orders_status import OrderInfo, OrdersStatusData

        raw = await mcp._llm_research.generate_widget_data(
            "ORDERS_STATUS",
            symbol,
            WIDGET_SCHEMAS["ORDERS_STATUS"],
            f"Generate realistic order status data for {symbol}.",
        )
        if raw:
            try:
                order_list = [OrderInfo(**o) for o in raw.get("orders", [])]
                orders = OrdersStatusData(
                    asset=raw.get("asset", symbol),
                    orders=order_list,
                    total_pending=raw.get("total_pending", 0),
                    total_filled=raw.get("total_filled", 0),
                    avg_fill_price=raw.get("avg_fill_price", 0),
                )
            except Exception:
                pass

    # Fallback to mock
    if orders is None:
        mock = MockScenarios(asset=symbol)
        orders = mock.orders_status()

    html = render_orders_status_html(orders)
    await send_widget(html, "ORDERS_STATUS", symbol)

    # LLM summary
    if mcp.has_llm_research:
        summary = await mcp.generate_summary(
            "ORDERS_STATUS",
            symbol,
            orders.__dict__ if hasattr(orders, "__dict__") else {},
        )
        if summary:
            await bus.send_message(summary)

    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


# ---------------------------------------------------------------------------
# Core flow handlers
# ---------------------------------------------------------------------------


async def handle_dashboard(asset: Asset, profile: UserProfile, params: dict | None = None):
    """V7.0 core flow: progressively build and stream dashboard widgets."""
    request_id, request_kind = _request_meta(params, "dashboard")
    await send_flow_state("analysis_flow", asset_symbol=asset.symbol, context="building dashboard")
    await send_request_state(
        "Collecting context",
        progress=8,
        request_kind=request_kind,
        request_id=request_id,
    )
    symbol = asset.symbol
    styles_sent = False

    async def _send_dashboard_widget(html: str, widget_type: str) -> None:
        nonlocal styles_sent
        await send_widget(html, widget_type, symbol)
        styles_sent = True

    await send_request_state(
        "Preparing market snapshot",
        progress=16,
        request_kind=request_kind,
        request_id=request_id,
    )

    try:
        run = await chat_pipeline.run_dashboard(mcp=mcp, asset_symbol=symbol)
    except Exception as exc:
        await send_pipeline_summary(
            run_id=uuid.uuid4().hex[:12],
            scenario="dashboard",
            asset_symbol=symbol,
            status="failed",
            error=type(exc).__name__,
        )
        await bus.send_message(f"Dashboard pipeline failed: {type(exc).__name__}")
        return
    plan = chat_pipeline.planner.build("dashboard")
    stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}
    renderers = {
        "QUICK_STATS": render_quick_stats_html,
        "MARKET_MOOD": render_market_mood_html,
        "FLOW_PRESSURE": render_flow_pressure_html,
        "LEVELS": render_levels_html,
        "INDICATORS": render_indicators_html,
        "WHALE_TRACKER": render_whale_tracker_html,
    }

    total = max(1, len(run.widget_payloads))
    order = ["QUICK_STATS", "MARKET_MOOD", "FLOW_PRESSURE", "LEVELS", "INDICATORS", "WHALE_TRACKER"]
    t_asm = time.perf_counter()
    for idx, widget_type in enumerate(order, start=1):
        payload = run.widget_payloads.get(widget_type)
        if payload is None:
            continue
        payload = validate_widget_payload(widget_type, payload)
        progress = min(95, 16 + int((idx / total) * 76))
        stage = stage_by_widget.get(widget_type, f"Building {widget_type.lower()}")
        await send_request_state(
            stage,
            progress=progress,
            request_kind=request_kind,
            request_id=request_id,
        )
        renderer = renderers[widget_type]
        await _send_dashboard_widget(
            renderer(payload, include_styles=not styles_sent),
            widget_type,
        )

    assembly_ms = int((time.perf_counter() - t_asm) * 1000)
    logger.info(
        "Pipeline stage metric",
        extra={
            "event": "pipeline_stage_metric",
            "scenario": "dashboard",
            "pipeline_run_id": run.run_id,
            "stage": "widget_assembly",
            "latency_ms": assembly_ms,
        },
    )
    run.stage_metrics_ms["widget_assembly"] = assembly_ms

    # Log data source per widget for debugging
    sources = _widget_sources(run.widget_payloads)
    logger.info(
        "Dashboard data sources",
        extra={"event": "dashboard_data_sources", "sources": sources, "asset": symbol},
    )

    await send_pipeline_summary(
        run_id=run.run_id,
        scenario="dashboard",
        asset_symbol=symbol,
        status="completed",
        stage_metrics_ms=run.stage_metrics_ms,
        widget_completeness=_widget_completeness(run.widget_payloads),
        widget_sources=sources,
    )
    await save_coin_context(symbol)

    # Generate LLM dashboard summary if available
    dashboard_summary = ""
    if mcp.has_llm_research:
        summary_context = {
            wt: getattr(p, "model_dump", lambda: {})(mode="json")
            if hasattr(p, "model_dump")
            else {}
            for wt, p in run.widget_payloads.items()
        }
        dashboard_summary = await mcp.generate_summary(
            "DASHBOARD",
            symbol,
            summary_context,
        )

    agent: BaseAgent = session.get("trade_agent")
    persona = agent.persona_name if agent else "Agent"
    summary_text = (
        dashboard_summary or f"Dashboard loaded. **{persona}** is ready to generate a setup."
    )
    await bus.ask_action(
        summary_text,
        [
            {
                "name": "generate_setup",
                "label": "Generate Setup (5cr)",
                "payload": {"value": asset.symbol},
                "tooltip": "Generate a trade setup based on dashboard data",
            }
        ],
    )
    await send_request_state(
        "Dashboard ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_analyze(asset: Asset, profile: UserProfile, params: dict | None = None):
    """Pull one-shot context snapshot and display as widget."""
    request_id, request_kind = _request_meta(params, "analyze")
    await send_request_state(
        "Collecting context",
        progress=15,
        request_kind=request_kind,
        request_id=request_id,
    )
    await bus.send_step_output(
        "Context Snapshot", f"Pulling unified snapshot for {asset.symbol}..."
    )
    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
        mcp=mcp,
    )
    session.set("last_snapshot", snapshot)
    await save_coin_context(asset.symbol)

    html = render_snapshot_html(snapshot)
    await send_request_state(
        "Preparing widgets",
        progress=80,
        request_kind=request_kind,
        request_id=request_id,
    )
    await send_widget(html, "SNAPSHOT", asset.symbol)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_trade_plan(asset: Asset, profile: UserProfile, params: dict | None = None):
    """Generate and display a trade plan using persona-based agent.

    V7.0 flow: Setup Card → Confirm → Execute
    """
    request_id, request_kind = _request_meta(params, "trade_setup")
    await send_flow_state("setup_flow", asset_symbol=asset.symbol, context="building trade setup")
    await send_request_state(
        "Request accepted",
        progress=5,
        request_kind=request_kind,
        request_id=request_id,
    )
    snapshot = session.get("last_snapshot")
    if not snapshot or snapshot.asset != asset.symbol:
        await send_request_state(
            "Building context snapshot",
            progress=25,
            request_kind=request_kind,
            request_id=request_id,
        )
        await bus.send_step_output("Context Snapshot", f"Pulling snapshot for {asset.symbol}...")
        snapshot = await build_snapshot(
            asset=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            mcp=mcp,
        )
        session.set("last_snapshot", snapshot)
        await save_coin_context(asset.symbol)

    trade_agent: BaseAgent = session.get("trade_agent")

    try:
        await send_request_state(
            "Running AI trade analysis",
            progress=55,
            request_kind=request_kind,
            request_id=request_id,
        )
        await bus.send_step_output(
            trade_agent.persona_name, f"{trade_agent.persona_name} analyzing snapshot..."
        )
        plan = await trade_agent.generate_plan(snapshot, profile)
    except RuntimeError as exc:
        await bus.send_message(f"**Agent error:** {exc}")
        return
    except Exception as exc:
        await bus.send_message(
            f"**Agent error:** Failed to generate trade plan — {type(exc).__name__}: {exc}"
        )
        return

    session.set("pending_plan", plan)
    setups: dict = session.get("trade_setups", {})
    now_iso = datetime.now(timezone.utc).isoformat()
    first_entry = plan.entries[0].price if plan.entries else None
    first_tp = plan.take_profits[0].price if plan.take_profits else None
    setups[plan.plan_id] = {
        "planId": plan.plan_id,
        "asset": plan.asset,
        "status": "draft",
        "side": plan.side,
        "timeframe": plan.timeframe,
        "entry": first_entry,
        "target": first_tp,
        "stop": plan.stop_loss,
        "riskPct": plan.allocation_pct,
        "expectedRr": plan.expected_rr,
        "executionStatus": "pending",
        "confirmed": False,
        "executed": False,
        "createdAt": now_iso,
        "updatedAt": now_iso,
        "planData": plan.model_dump(mode="json"),
        "_setup_version": 1,
    }
    session.set("trade_setups", setups)
    await save_coin_context(asset.symbol)
    await send_request_state(
        "Preparing setup widgets",
        progress=85,
        request_kind=request_kind,
        request_id=request_id,
    )

    # Build setup + confirm progressively from plan data (no mock).
    setup_html = render_setup_card_html(plan, profile)
    from widgets.html.confirm import ConfirmData

    avg_entry = plan.avg_entry_price()
    confirm_data = ConfirmData(
        asset=plan.asset,
        side=plan.side.value,
        entry_price=round(avg_entry, 2),
        stop_loss=plan.stop_loss,
        take_profits=[{"price": tp.price, "label": tp.label} for tp in plan.take_profits],
        allocation_pct=plan.allocation_pct,
        allocation_usd=round(profile.credits_balance * plan.allocation_pct / 100, 2),
        risk_reward=plan.expected_rr,
        plan_id=plan.plan_id,
    )
    confirm_html = render_confirm_html(confirm_data)

    actions = [
        {
            "name": "confirm_execute",
            "label": "Confirm & Execute",
            "payload": {"value": plan.plan_id},
            "tooltip": "Send this plan to the financial layer for execution",
        },
        {
            "name": "show_trace",
            "label": "Show Decision Trace",
            "payload": {"value": plan.plan_id},
            "tooltip": "See why the agent chose this setup",
        },
        {
            "name": "cancel_plan",
            "label": "Cancel",
            "payload": {"value": plan.plan_id},
            "tooltip": "Discard this plan",
        },
    ]

    await send_request_state(
        "Building setup card",
        progress=78,
        request_kind=request_kind,
        request_id=request_id,
    )
    await send_widget(setup_html, "SETUP", asset.symbol)

    await send_request_state(
        "Building confirmation card",
        progress=90,
        request_kind=request_kind,
        request_id=request_id,
    )
    await send_widget(confirm_html, "CONFIRM", asset.symbol)
    await bus.ask_action(
        "**Ready for execution.** Review the setup above, then confirm or cancel.",
        actions,
    )
    await send_request_state(
        "Trade setup ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )
    await send_setup_state(asset.symbol)


async def handle_status(params: dict | None = None):
    """Show status of all active positions for this asset."""
    request_id, request_kind = _request_meta(params, "status")
    asset: Asset | None = session.get("asset")
    symbol = asset.symbol if asset else ""
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )
    positions: dict = session.get("positions", {})

    if not positions:
        await send_flow_state(
            "execution_flow",
            status="idle",
            asset_symbol=symbol,
            context="no active positions",
        )
        await bus.send_message("No active positions for this asset.")
        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
        )
        return

    await send_flow_state(
        "execution_flow",
        asset_symbol=symbol,
        context="checking active positions",
    )

    items = list(positions.items())
    total = len(items)
    for idx, (_pos_id, position) in enumerate(items, start=1):
        await send_request_state(
            f"Building position {idx}/{total}",
            progress=min(95, 35 + int((idx / max(1, total)) * 55)),
            request_kind=request_kind,
            request_id=request_id,
        )
        html = render_position_status_html(position)
        await send_widget(html, "POSITION_STATUS", position.asset)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_global_feed(params: dict | None = None):
    """Show the global feed with live events, setups, and alerts."""
    request_id, request_kind = _request_meta(params, "feed")
    await send_request_state(
        "Collecting context",
        progress=25,
        request_kind=request_kind,
        request_id=request_id,
    )
    await bus.send_step_output("Global Feed", "Loading global feed...")
    feed_items = await mcp.get_global_feed()

    first_setup_asset = ""
    total = len(feed_items)
    for idx, item in enumerate(feed_items, start=1):
        stage_label = "Building feed item"
        if item["type"] == "ONCHAIN_EVENT":
            stage_label = "Building on-chain event"
        elif item["type"] == "NEWS":
            stage_label = "Building news card"
        elif item["type"] == "SETUP":
            stage_label = "Building setup summary"

        await send_request_state(
            f"{stage_label} ({idx}/{total})",
            progress=min(95, 30 + int((idx / max(1, total)) * 60)),
            request_kind=request_kind,
            request_id=request_id,
        )

        card = item["content"]

        if item["type"] == "ONCHAIN_EVENT":
            html = render_onchain_event_html(card)
            await send_widget(html, "ONCHAIN_EVENT")
        elif item["type"] == "NEWS":
            html = render_news_html(card)
            await send_widget(html, "NEWS")
        elif item["type"] == "SETUP":
            if not first_setup_asset:
                first_setup_asset = card.asset
            await bus.send_message(
                f"**SETUP** — {card.asset} {card.side} — {item['age']}\n\n"
                f'"{card.thesis_short}"\n'
                f"Entry: ${card.entry_price:,.0f} | SL: {card.sl_pct}%\n"
                f"Conf: {card.confidence}"
            )

    actions: list[dict] = []
    if first_setup_asset:
        actions.append(
            {
                "name": "apply_setup",
                "label": "Apply Order",
                "payload": {"value": first_setup_asset},
                "tooltip": "Apply this setup to the order panel",
            }
        )

    if actions:
        await bus.ask_action("Apply setup to order panel?", actions)
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_model_info(params: dict | None = None):
    """Show current LLM provider information."""
    request_id, request_kind = _request_meta(params, "model")
    await send_request_state(
        "Collecting context",
        progress=30,
        request_kind=request_kind,
        request_id=request_id,
    )
    await send_llm_state()
    await send_request_state(
        "Analysis ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_natural_language(
    text: str,
    asset: Asset,
    profile: UserProfile,
    params: dict | None = None,
):
    """Handle free-form messages by interpreting intent.

    Uses word-boundary regex matching (\\b) instead of naive split()
    to prevent false positives like "don't stop" matching "stop" or
    "marketplace" matching "market".
    Multi-word phrases (e.g. "take profit") are checked first.

    When an LLM research provider is available, free-form questions that
    don't match any command pattern are answered conversationally by the
    live model — with context from the current asset and recent widgets.
    """

    analyze_keywords = [
        "look",
        "check",
        "market",
        "price",
        "analysis",
        "snapshot",
        "context",
    ]
    plan_keywords = [
        "buy",
        "sell",
        "long",
        "short",
        "entry",
        "trade",
        "open",
        "setup",
    ]
    # Multi-word phrases must come before single words in the pattern
    manage_keywords = ["take profit", "stop", "close", "exit", "move", "tp", "sl"]

    lowered = text.lower()
    request_id, request_kind = _request_meta(params, "follow_up")
    token_match = re.search(r"\b(btc|eth|sol|bnb|arb)\b", lowered)
    target_asset = KNOWN_ASSETS.get(token_match.group(1).upper(), asset) if token_match else asset
    pending_plan = session.get("pending_plan")
    setups: dict = session.get("trade_setups", {}) or {}
    positions: dict = session.get("positions", {}) or {}

    help_phrases = [
        "what can you do",
        "what are your commands",
        "show commands",
        "help",
        "commands",
        "что ты умеешь",
        "что ты умеешь делать",
        "что умеешь",
        "помощь",
        "команды",
    ]

    def _match(keywords: list[str]) -> bool:
        """Return True if any keyword matches as a whole word in the text."""
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                return True
        return False

    if any(phrase in lowered for phrase in help_phrases):
        from widgets.html import render_command_catalog_html

        token = asset.symbol
        commands = [
            ("Dashboard", "Auto-widget overview for current asset", "Free", "dashboard"),
            ("Market Mood", "Sentiment and momentum pulse", "1 cr", "market mood"),
            ("Show Whales", "Whale flows and notable transactions", "2 cr", "show whales"),
            ("Today's Alpha", "Curated trade setups for today", "2 cr", "today's alpha"),
            ("Analyze", "Comprehensive analysis card", "5 cr", "analyze"),
            ("Snapshot", "Raw full context snapshot", "5 cr", "snapshot"),
            ("Plan", "Generate trade plan with entry/SL/TP", "5 cr", "plan"),
            (
                f"Is {token} Safe?",
                "On-chain safety deep dive and risk flags",
                "3 cr",
                f"is {token} safe",
            ),
            ("Ideas", "AI-generated trade ideas", "1 cr", "ideas"),
            ("Compare", "Token comparison and relative edge", "2 cr", "compare"),
            ("Orders", "Active orders and fill status", "Free", "orders"),
            ("Risk", "Risk warnings and exposure checks", "Free", "risk"),
            ("Audit", "Decision trace and reasoning factors", "Free", "audit"),
            ("Feed", "Global market and on-chain events", "Free", "feed"),
            ("Status", "Open positions and position state", "Free", "status"),
            ("Model", "Current LLM/provider information", "Free", "model"),
            ("Reset Profile", "Re-run onboarding and profile setup", "Free", "reset profile"),
        ]
        html = render_command_catalog_html(commands, asset=token, include_styles=True)
        await send_widget(html, "COMMAND_CATALOG", token)
        return
    elif "orders" in lowered or "order status" in lowered:
        await handle_orders_status(
            target_asset,
            params={"__request_id": request_id, "__request_kind": "orders"},
        )
    elif "cancel all" in lowered and ("order" in lowered or positions):
        kept = {}
        removed = 0
        for pos_id, pos in positions.items():
            if str(getattr(pos, "asset", "")).upper() == target_asset.symbol:
                removed += 1
                continue
            kept[pos_id] = pos
        session.set("positions", kept)
        await save_coin_context(target_asset.symbol)
        await bus.send_message(
            f"Cancelled tracking for {removed} active order(s) on {target_asset.symbol}."
        )
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind="orders",
            request_id=request_id,
            asset_symbol=target_asset.symbol,
        )
    elif ("modify" in lowered or "update" in lowered) and (
        "order" in lowered or "plan" in lowered or "setup" in lowered
    ):
        if pending_plan or setups:
            await handle_decision_trace(
                target_asset,
                profile,
                {"__request_id": request_id, "__request_kind": "modify_setup"},
            )
            await bus.send_message(
                "Modify flow detected. Review trace above and use"
                " setup actions (Confirm / Cancel / Close Setup)."
            )
        else:
            await bus.send_message("No active setup to modify for this asset.")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind="modify_setup",
            request_id=request_id,
            asset_symbol=target_asset.symbol,
        )
    elif "cancel" in lowered and ("plan" in lowered or "setup" in lowered):
        from chat.setup_manager import setup_manager

        latest_id = next(reversed(setups.keys()), None) if setups else None
        if latest_id:
            cancelled = await setup_manager.cancel_setup(latest_id, source="natural_language")
            if cancelled:
                await bus.send_message(f"Setup `{latest_id}` cancelled.")
            else:
                await bus.send_message("Setup already in terminal state.")
        else:
            await bus.send_message("No active setup to cancel.")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind="modify_setup",
            request_id=request_id,
            asset_symbol=target_asset.symbol,
        )
    elif _match(plan_keywords):
        await run_billed(
            profile,
            "trade_plan",
            source="natural_language",
            command=text,
            operation=lambda: handle_trade_plan(
                asset,
                profile,
                {"__request_id": request_id, "__request_kind": "trade_setup"},
            ),
        )
    elif _match(manage_keywords):
        await handle_status({"__request_id": request_id, "__request_kind": "status"})
    elif _match(analyze_keywords):
        await run_billed(
            profile,
            "analyze",
            source="natural_language",
            command=text,
            operation=lambda: handle_analyze(
                asset,
                profile,
                {"__request_id": request_id, "__request_kind": "analyze"},
            ),
        )
    else:
        followup_request_id = request_id
        await send_request_state(
            "Reviewing previous context",
            progress=30,
            request_kind=request_kind,
            request_id=followup_request_id,
            asset_symbol=target_asset.symbol,
        )
        # LLM-powered conversational follow-up
        if mcp.has_llm_research:
            await send_request_state(
                "Interpreting widget context",
                progress=62,
                request_kind=request_kind,
                request_id=followup_request_id,
                asset_symbol=target_asset.symbol,
            )
            # Build context from recent widgets and session state
            widget_context_parts = []
            last_snapshot = session.get("last_snapshot")
            if last_snapshot:
                widget_context_parts.append(
                    f"Last snapshot for {last_snapshot.asset}: "
                    f"technical={json.dumps(last_snapshot.technical, default=str)[:500]}, "
                    f"risk_flags={last_snapshot.risk_flags}"
                )
            pipeline_summary = session.get("pipeline_summary")
            if pipeline_summary:
                widget_context_parts.append(
                    f"Last pipeline: {pipeline_summary.get('scenario', '')} "
                    f"status={pipeline_summary.get('status', '')}"
                )
            if setups:
                latest_setup = list(setups.values())[-1]
                widget_context_parts.append(
                    f"Active setup: {latest_setup.get('asset', '')} "
                    f"{latest_setup.get('side', '')} "
                    f"entry={latest_setup.get('entry', '')} "
                    f"status={latest_setup.get('status', '')}"
                )

            widget_context = "\n".join(widget_context_parts) if widget_context_parts else ""
            answer = await mcp.generate_followup(
                text,
                target_asset.symbol,
                widget_context,
            )
            if answer:
                await bus.send_message(answer)
                await send_request_state(
                    "Follow-up ready",
                    status="done",
                    progress=100,
                    request_kind=request_kind,
                    request_id=followup_request_id,
                    asset_symbol=target_asset.symbol,
                )
                return

        await bus.send_message(
            "I couldn't fully map that to a command, but I kept your current flow context. "
            "Try a direct action like `orders ETH`, `modify plan`, `cancel all ETH`, or `plan`."
        )
        await send_request_state(
            "Follow-up ready",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=followup_request_id,
            asset_symbol=target_asset.symbol,
        )


# ---------------------------------------------------------------------------
# Template adapter handlers — thin wrappers for templates that reuse
# existing command handlers (which have different signatures).
# ---------------------------------------------------------------------------


async def handle_profiling(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile setup / onboarding."""
    from onboarding.flow import run_onboarding
    from widgets.html import render_profile_update_html as _render_profile

    request_id, request_kind = _request_meta(params, "profiling")
    await send_request_state(
        STAGE_LABELS["preparing_profile"],
        progress=20,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    new_profile = await run_onboarding()
    await update_profile(new_profile)
    html = _render_profile(new_profile)
    await send_request_state(
        "Building profile widget",
        progress=75,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "PROFILE_UPDATE")
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await send_request_state(
        "Profile ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )


async def handle_asset_snapshot(asset: Asset, profile: UserProfile, params: dict):
    """Template: full asset snapshot."""
    request_id, request_kind = _request_meta(params, "analyze")
    await handle_analyze(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": request_kind},
    )


async def handle_quick_research(asset: Asset, profile: UserProfile, params: dict):
    """Template: quick research — mood + narrative pulse."""
    token = params.get("token", asset.symbol).upper()
    request_id, request_kind = _request_meta(params, "quick_research")
    plan = chat_pipeline.planner.build("quick_research")
    stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}

    t_asm = time.perf_counter()
    try:
        run = await chat_pipeline.run_quick_research(mcp=mcp, asset_symbol=token)
    except Exception as exc:
        await send_pipeline_summary(
            run_id=uuid.uuid4().hex[:12],
            scenario="quick_research",
            asset_symbol=token,
            status="failed",
            error=type(exc).__name__,
        )
        await bus.send_message(f"Quick research pipeline failed: {type(exc).__name__}")
        return
    total = max(1, len(run.widget_payloads))
    order = ["MARKET_MOOD", "NARRATIVE_PULSE"]
    renderers = {
        "MARKET_MOOD": render_market_mood_html,
        "NARRATIVE_PULSE": render_narrative_pulse_html,
    }

    for idx, widget_type in enumerate(order, start=1):
        payload = run.widget_payloads.get(widget_type)
        if payload is None:
            continue
        payload = validate_widget_payload(widget_type, payload)
        progress = min(95, 30 + int((idx / total) * 60))
        await send_request_state(
            stage_by_widget.get(widget_type, f"Building {widget_type.lower()}"),
            progress=progress,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=token,
        )
        renderer = renderers[widget_type]
        await send_widget(renderer(payload), widget_type, token)

    assembly_ms = int((time.perf_counter() - t_asm) * 1000)
    logger.info(
        "Pipeline stage metric",
        extra={
            "event": "pipeline_stage_metric",
            "scenario": "quick_research",
            "pipeline_run_id": run.run_id,
            "stage": "widget_assembly",
            "latency_ms": assembly_ms,
        },
    )
    run.stage_metrics_ms["widget_assembly"] = assembly_ms

    # Log data source per widget for debugging
    sources = _widget_sources(run.widget_payloads)
    logger.info(
        "Quick research data sources",
        extra={"event": "quick_research_data_sources", "sources": sources, "asset": token},
    )

    await send_pipeline_summary(
        run_id=run.run_id,
        scenario="quick_research",
        asset_symbol=token,
        status="completed",
        stage_metrics_ms=run.stage_metrics_ms,
        widget_completeness=_widget_completeness(run.widget_payloads),
        widget_sources=sources,
    )
    await save_coin_context(token)

    # Generate LLM summary if available
    if mcp.has_llm_research:
        summary_context = {
            wt: getattr(p, "model_dump", lambda: {})(mode="json")
            if hasattr(p, "model_dump")
            else {}
            for wt, p in run.widget_payloads.items()
        }
        summary = await mcp.generate_summary("QUICK_RESEARCH", token, summary_context)
        if summary:
            await bus.send_message(summary)


async def handle_risk_overview(asset: Asset, profile: UserProfile, params: dict):
    """Template: risk overview — portfolio + risk warnings."""
    request_id, request_kind = _request_meta(params, "risk_overview")

    plan = chat_pipeline.planner.build("risk_overview")
    stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}

    t_asm = time.perf_counter()
    try:
        run = await chat_pipeline.run_risk_overview(
            mcp=mcp,
            asset_symbol=asset.symbol,
            user_id=profile.user_id,
        )
    except Exception as exc:
        await send_pipeline_summary(
            run_id=uuid.uuid4().hex[:12],
            scenario="risk_overview",
            asset_symbol=asset.symbol,
            status="failed",
            error=type(exc).__name__,
        )
        await bus.send_message(f"Risk overview pipeline failed: {type(exc).__name__}")
        return

    card = run.widget_payloads.get("PORTFOLIO_ANALYSIS")
    warning = None

    if card is not None:
        card = validate_widget_payload("PORTFOLIO_ANALYSIS", card)
        await send_request_state(
            stage_by_widget.get("PORTFOLIO_ANALYSIS", "Building portfolio analysis"),
            progress=45,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(render_portfolio_analysis_html(card), "PORTFOLIO_ANALYSIS", asset.symbol)

    if card is not None and card.rebalance_suggestions:
        await bus.ask_action(
            "Want to execute the suggested rebalance?",
            [
                {
                    "name": "quick_action",
                    "label": "Execute Rebalance",
                    "payload": {"value": "rebalance"},
                },
                {"name": "dismiss", "label": "Not now", "payload": {"value": "dismiss"}},
            ],
        )

    await send_request_state(
        stage_by_widget.get("RISK_WARNING", "Building risk warnings"),
        progress=80,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    # Try LLM research for risk warning
    if mcp.has_llm_research:
        from llm.research import WIDGET_SCHEMAS
        from widgets.html.risk_warning import RiskWarningData

        raw = await mcp._llm_research.generate_widget_data(
            "RISK_WARNING",
            asset.symbol,
            WIDGET_SCHEMAS["RISK_WARNING"],
            f"Generate realistic risk warnings for {asset.symbol}"
            " based on current market conditions.",
        )
        if raw:
            try:
                warning = RiskWarningData(**raw)
            except Exception:
                pass
    # Fallback to mock
    if warning is None:
        warning = MockScenarios(asset=asset.symbol).risk_warning()
    warning = validate_widget_payload("RISK_WARNING", warning)
    await send_widget(render_risk_warning_html(warning), "RISK_WARNING", asset.symbol)

    assembly_ms = int((time.perf_counter() - t_asm) * 1000)
    logger.info(
        "Pipeline stage metric",
        extra={
            "event": "pipeline_stage_metric",
            "scenario": "risk_overview",
            "pipeline_run_id": run.run_id,
            "stage": "widget_assembly",
            "latency_ms": assembly_ms,
        },
    )
    run.stage_metrics_ms["widget_assembly"] = assembly_ms
    summary_payloads = dict(run.widget_payloads)
    summary_payloads["RISK_WARNING"] = warning
    await send_pipeline_summary(
        run_id=run.run_id,
        scenario="risk_overview",
        asset_symbol=asset.symbol,
        status="completed",
        stage_metrics_ms=run.stage_metrics_ms,
        widget_completeness=_widget_completeness(summary_payloads),
        widget_sources=_widget_sources(summary_payloads),
    )
    await save_coin_context(asset.symbol)


async def handle_orders_status_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: orders status."""
    await handle_orders_status(asset, profile, params)


async def handle_pre_trade(asset: Asset, profile: UserProfile, params: dict):
    """Template: pre-trade analysis — snapshot + trade plan."""
    request_id, request_kind = _request_meta(params, "pre_trade")
    await send_flow_state("setup_flow", asset_symbol=asset.symbol, context="pre-trade package")
    await send_request_state(
        "Collecting context",
        progress=10,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    trade_agent: BaseAgent = session.get("trade_agent")
    if not trade_agent:
        await bus.send_message("Trade agent not initialized.")
        return

    plan = chat_pipeline.planner.build("pre_trade")
    stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}

    t_asm = time.perf_counter()
    try:
        run = await chat_pipeline.run_pre_trade(
            mcp=mcp,
            asset_symbol=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            trade_agent=trade_agent,
            profile=profile,
        )
    except Exception as exc:
        await send_pipeline_summary(
            run_id=uuid.uuid4().hex[:12],
            scenario="pre_trade",
            asset_symbol=asset.symbol,
            status="failed",
            error=type(exc).__name__,
        )
        await bus.send_message(f"Pre-trade pipeline failed: {type(exc).__name__}")
        return

    snapshot = run.widget_payloads.get("SNAPSHOT")
    trade_plan = run.widget_payloads.get("SETUP")
    if snapshot is None or trade_plan is None:
        await bus.send_message("Pre-trade pipeline failed to produce required outputs.")
        return

    snapshot = validate_widget_payload("SNAPSHOT", snapshot)
    trade_plan = validate_widget_payload("SETUP", trade_plan)

    session.set("last_snapshot", snapshot)
    session.set("pending_plan", trade_plan)

    setups: dict = session.get("trade_setups", {})
    now_iso = datetime.now(timezone.utc).isoformat()
    first_entry = trade_plan.entries[0].price if trade_plan.entries else None
    first_tp = trade_plan.take_profits[0].price if trade_plan.take_profits else None
    setups[trade_plan.plan_id] = {
        "planId": trade_plan.plan_id,
        "asset": trade_plan.asset,
        "status": "draft",
        "side": trade_plan.side,
        "timeframe": trade_plan.timeframe,
        "entry": first_entry,
        "target": first_tp,
        "stop": trade_plan.stop_loss,
        "riskPct": trade_plan.allocation_pct,
        "expectedRr": trade_plan.expected_rr,
        "executionStatus": "pending",
        "confirmed": False,
        "executed": False,
        "createdAt": now_iso,
        "updatedAt": now_iso,
        "planData": trade_plan.model_dump(mode="json"),
        "_setup_version": 1,
    }
    session.set("trade_setups", setups)
    await save_coin_context(asset.symbol)

    await send_request_state(
        stage_by_widget.get("SNAPSHOT", "Building context snapshot"),
        progress=40,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(render_snapshot_html(snapshot), "SNAPSHOT", asset.symbol)

    await send_request_state(
        stage_by_widget.get("SETUP", "Building setup card"),
        progress=72,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(render_setup_card_html(trade_plan, profile), "SETUP", asset.symbol)

    await send_request_state(
        stage_by_widget.get("CONFIRM", "Building confirmation card"),
        progress=88,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    from widgets.html.confirm import ConfirmData as _ConfirmData

    _avg_entry = trade_plan.avg_entry_price()
    confirm_data = _ConfirmData(
        asset=trade_plan.asset,
        side=trade_plan.side.value if hasattr(trade_plan.side, "value") else trade_plan.side,
        entry_price=round(_avg_entry, 2),
        stop_loss=trade_plan.stop_loss,
        take_profits=[{"price": tp.price, "label": tp.label} for tp in trade_plan.take_profits],
        allocation_pct=trade_plan.allocation_pct,
        allocation_usd=round(profile.credits_balance * trade_plan.allocation_pct / 100, 2),
        risk_reward=trade_plan.expected_rr,
        plan_id=trade_plan.plan_id,
    )
    confirm_data = validate_widget_payload("CONFIRM", confirm_data)
    await send_widget(render_confirm_html(confirm_data), "CONFIRM", asset.symbol)

    actions = [
        {
            "name": "confirm_execute",
            "label": "Confirm & Execute",
            "payload": {"value": trade_plan.plan_id},
            "tooltip": "Send this plan to the financial layer for execution",
        },
        {
            "name": "show_trace",
            "label": "Show Decision Trace",
            "payload": {"value": trade_plan.plan_id},
            "tooltip": "See why the agent chose this setup",
        },
        {
            "name": "cancel_plan",
            "label": "Cancel",
            "payload": {"value": trade_plan.plan_id},
            "tooltip": "Discard this plan",
        },
    ]
    await bus.ask_action(
        "**Pre-trade package ready.** Review snapshot and setup, then confirm or cancel.",
        actions,
    )

    assembly_ms = int((time.perf_counter() - t_asm) * 1000)
    logger.info(
        "Pipeline stage metric",
        extra={
            "event": "pipeline_stage_metric",
            "scenario": "pre_trade",
            "pipeline_run_id": run.run_id,
            "stage": "widget_assembly",
            "latency_ms": assembly_ms,
        },
    )
    run.stage_metrics_ms["widget_assembly"] = assembly_ms
    summary_payloads = dict(run.widget_payloads)
    summary_payloads["CONFIRM"] = confirm_data
    await send_pipeline_summary(
        run_id=run.run_id,
        scenario="pre_trade",
        asset_symbol=asset.symbol,
        status="completed",
        stage_metrics_ms=run.stage_metrics_ms,
        widget_completeness=_widget_completeness(summary_payloads),
    )
    await save_coin_context(asset.symbol)

    await send_request_state(
        "Pre-trade ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_setup_state(asset.symbol)


async def handle_confirm_execute_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: confirm pending plan execution."""
    request_id, request_kind = _request_meta(params, "execution")
    await send_request_state(
        "Preparing execution",
        progress=35,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    plan = session.get("pending_plan")
    if not plan:
        await bus.send_message("No pending plan to execute. Try asking for a trade setup first.")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
            asset_symbol=asset.symbol,
        )
        return

    html = render_confirm_html(plan)
    await send_request_state(
        "Building confirm widget",
        progress=80,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "CONFIRM", asset.symbol)
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_cancel_orders_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: cancel orders for an asset."""
    token = params.get("token", asset.symbol).upper()
    await handle_orders_status(asset, profile, params)
    await bus.send_message(f"Order cancellation for {token} — coming in next release.")


async def handle_position_management(asset: Asset, profile: UserProfile, params: dict):
    """Template: position management — show status + actions."""
    request_id, request_kind = _request_meta(params, "status")
    await handle_status({"__request_id": request_id, "__request_kind": request_kind})


async def handle_level_monitoring(asset: Asset, profile: UserProfile, params: dict):
    """Template: level monitoring / alerts."""
    request_id, request_kind = _request_meta(params, "analyze")
    await send_request_state(
        "Collecting context",
        progress=25,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await bus.send_step_output("Levels", f"Fetching key levels for {asset.symbol}...")
    card = await mcp.get_levels(asset.symbol)

    html = render_levels_html(card)
    await send_request_state(
        "Building levels widget",
        progress=78,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )
    await send_widget(html, "LEVELS", asset.symbol)
    await bus.send_message("Level alert system — coming in next release.")
    await send_request_state(
        "Done",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )


async def handle_decision_audit_template(asset: Asset, profile: UserProfile, params: dict):
    """Template adapter: decision audit."""
    await handle_decision_trace(asset, profile, params)


async def handle_profile_recast(asset: Asset, profile: UserProfile, params: dict):
    """Template: profile recast — re-run onboarding."""
    await handle_profiling(asset, profile, params)


async def handle_analysis_only(asset: Asset, profile: UserProfile, params: dict):
    """Template: analysis-only mode — snapshot without execution."""
    request_id, request_kind = _request_meta(params, "analyze")
    await handle_analyze(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": request_kind},
    )
    await bus.send_message(
        "Analysis complete. This is **analysis-only mode** — "
        "no orders will be placed.\n\n"
        "Export or save these levels for your own execution."
    )


# Template name -> handler mapping (all 25 user-triggerable templates)
TEMPLATE_HANDLERS = {
    # Original 10
    "sentiment": handle_sentiment,
    "whale_tracker": handle_whale_tracker,
    "token_safety": handle_token_safety,
    "daily_alpha": handle_daily_alpha,
    "narrative": handle_narrative,
    "portfolio_analysis": handle_portfolio_analysis,
    "rebalance": handle_rebalance,
    "btc_analysis": handle_btc_analysis,
    "trade_ideas": handle_trade_ideas,
    "compare": handle_compare,
    # Newly wired 15
    "profiling": handle_profiling,
    "asset_snapshot": handle_asset_snapshot,
    "quick_research": handle_quick_research,
    "risk_overview": handle_risk_overview,
    "orders_status": handle_orders_status_template,
    "pre_trade": handle_pre_trade,
    "confirm_execute": handle_confirm_execute_template,
    "cancel_orders": handle_cancel_orders_template,
    "position_management": handle_position_management,
    "level_monitoring": handle_level_monitoring,
    "decision_audit": handle_decision_audit_template,
    "profile_recast": handle_profile_recast,
    "analysis_only": handle_analysis_only,
}
