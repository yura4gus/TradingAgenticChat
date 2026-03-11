"""State emitters — send_widget, send_request_state, send_process_state, etc.

Pure infrastructure for emitting state events to the frontend via message bus.
No business/domain logic. Extracted from ``chat/handlers.py`` in Phase 3.

Phase 6: Migrated from raw ``session.get()``/``session.set()`` to
``typed_session`` (alias ``ts``). Integrated ``RequestLifecycle`` state machine.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from agents.base import BaseAgent
from chat.billing import run_billed  # noqa: F401 — re-exported for backward compat
from chat.handlers.constants import (
    STAGE_LABELS,  # noqa: F401 — re-exported
    _EXPANDED_KINDS,
    _PROCESS_STANDARD,
)
from chat.message_bus import bus
from chat.request_lifecycle import RequestLifecycle, LifecycleStatus, TERMINAL_STATUSES
from runtime.session.adapter import session
from runtime.session.state import (
    KNOWN_ASSETS,  # noqa: F401 — re-exported
    credit_manager,
    mcp,
    save_coin_context,
)
from runtime.session.bindings import typed_session as ts
from chat.widget_contracts import validate_widget_payload  # noqa: F401 — re-exported
from credits.manager import TASK_COSTS
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html.contract import WidgetOutput

logger = get_logger(__name__)

# Maximum entries in the request_asset_map before pruning oldest
_REQUEST_ASSET_MAP_MAX = 200


# ---------------------------------------------------------------------------
# Helpers — buffer state events into CoinSession
# ---------------------------------------------------------------------------


def _buffer_state_event(asset_symbol: str, payload: dict) -> None:
    symbol = (asset_symbol or "").upper()
    if not symbol:
        return
    try:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(symbol)
        cs.buffer_state_event(payload)
    except Exception:
        logger.debug("Failed to buffer state event for %s", symbol)


# ---------------------------------------------------------------------------
# HTML widget message helper
# ---------------------------------------------------------------------------


async def send_widget(
    html: str | WidgetOutput, widget_type: str = "", asset: str = ""
) -> None:
    """Send a widget as inline HTML content.

    Phase 6: Accepts ``WidgetOutput`` directly — extracts html/widget_type/asset
    from the contract object when provided.
    """
    # Phase 6: Accept WidgetOutput contract objects
    if isinstance(html, WidgetOutput):
        wo = html
        html = wo.html
        widget_type = widget_type or wo.widget_type
        asset = asset or wo.asset

    resolved_asset = (asset or "").upper()
    if resolved_asset:
        active_asset = ts.asset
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

    # AST-2: Tag widget HTML with data-asset attribute for frontend filtering.
    # Wraps the HTML so the frontend can detect the widget's intended asset
    # and hide/show it when the user switches tabs.
    if resolved_asset and isinstance(html, str) and html.strip():
        html = f'<div data-asset="{resolved_asset}" data-widget-type="{widget_type}">{html}</div>'

    logger.info(
        "Widget rendered",
        extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
    )

    # Track in CoinSession widget_stack for hydration on coin switch
    resolved_asset = (asset or "").upper()
    if resolved_asset:
        try:
            from runtime.session.state import get_coin_session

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


# ---------------------------------------------------------------------------
# Request→Asset guard (Phase 6: uses typed_session + bounded map)
# ---------------------------------------------------------------------------


def _guard_request_asset(request_id: str, asset_symbol: str) -> str:
    """Pin request->asset mapping and prevent cross-session bleed.

    Phase 6: Uses ``typed_session`` and prunes the map when it exceeds
    ``_REQUEST_ASSET_MAP_MAX`` entries (fixes unbounded growth).
    """
    rid = (request_id or "").strip()
    symbol = (asset_symbol or "").upper().strip()
    if not rid:
        return symbol

    request_asset_map = ts.request_asset_map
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
        # Phase 6: Prune oldest entries to prevent unbounded growth
        if len(request_asset_map) > _REQUEST_ASSET_MAP_MAX:
            oldest = next(iter(request_asset_map.keys()))
            request_asset_map.pop(oldest, None)
        ts.request_asset_map = request_asset_map
    return symbol


# ---------------------------------------------------------------------------
# Request state emitter (Phase 6: uses typed_session + RequestLifecycle)
# ---------------------------------------------------------------------------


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
    """Emit request progress state via hidden tool step payload.

    Phase 6: Uses ``typed_session`` for all session access and creates
    ``RequestLifecycle`` objects for state machine validation.
    """
    resolved_symbol = (asset_symbol or "").upper()
    request_asset_map = ts.request_asset_map

    if request_id and not resolved_symbol:
        resolved_symbol = str(request_asset_map.get(request_id, "")).upper()
    if not resolved_symbol:
        active_asset = ts.asset
        resolved_symbol = active_asset.symbol if active_asset else ""
    resolved_symbol = _guard_request_asset(request_id, resolved_symbol)

    # --- Phase 1: Completion Gate ---
    if resolved_symbol and request_id:
        from runtime.session.state import get_coin_session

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
    prev_request_state = ts.request_state or {}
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
    ts.request_state = request_state
    if resolved_symbol:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.request_state = request_state

    resolved_mode = mode or ("expanded" if request_kind in _EXPANDED_KINDS else "compact")

    # --- Phase 1: Complete request on terminal status ---
    if resolved_symbol and request_id and status in ("done", "stopped"):
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.complete_request(request_id)

    # Only persist coin context on terminal status changes
    if resolved_symbol and status in ("done", "stopped"):
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist coin context for %s", resolved_symbol)
    # Unified: emit process_state only
    await send_process_state(
        request_id=request_id,
        request_kind=request_kind,
        stage=stage,
        status=status,
        progress=max(0, min(100, progress)),
        asset_symbol=resolved_symbol,
        mode=resolved_mode,
    )


# ---------------------------------------------------------------------------
# Process state helpers
# ---------------------------------------------------------------------------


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
    # AST-3: Use "Market" label for general requests instead of defaulting to BTC
    asset = (asset_symbol or "").upper()
    if not asset or asset == "GENERAL":
        asset = "Market"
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


# ---------------------------------------------------------------------------
# Process state emitter (Phase 6: uses typed_session)
# ---------------------------------------------------------------------------


async def send_process_state(
    *,
    request_id: str,
    request_kind: str,
    stage: str,
    status: str,
    progress: int,
    asset_symbol: str,
    mode: str = "",
) -> None:
    if not request_id:
        return

    asset_symbol = _guard_request_asset(request_id, asset_symbol)

    # --- Phase 1: Completion Gate for process_state ---
    if asset_symbol and request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        if not cs.is_request_active(request_id) and status != "done":
            logger.debug(
                "Completion gate blocked process_state for %s", request_id
            )
            return

    # --- Phase 2: Per-coin process traces ---
    if asset_symbol:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        traces = cs.process_traces
    else:
        traces = ts.process_trace_map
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
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        cs.process_traces = traces
    else:
        ts.process_trace_map = traces

    resolved_mode = mode or ("expanded" if normalized_kind in _EXPANDED_KINDS else "compact")

    payload = {
        "event": "process_state",
        "requestId": request_id,
        "requestKind": normalized_kind,
        "status": status,
        "progress": progress,
        "assetSymbol": asset_symbol,
        "stage": stage,
        "mode": resolved_mode,
        "taskHeader": task_header,
        "compactStatus": compact,
        "contextLine": f"Context: {asset_symbol or 'market'} pipeline",
        "expandedSteps": expanded,
        "widgetAssemblyStates": widget_states,
        "finalCompletion": final_completion,
    }
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)


# ---------------------------------------------------------------------------
# Process step emitter (V2 — runtime-driven process flow)
# ---------------------------------------------------------------------------


async def emit_process_step_event(flow: Any) -> None:
    """Emit a ``process_step`` event from a ProcessFlow object.

    This is the V2 process emitter that replaces the legacy process_state path.
    It emits the exact runtime state: only steps that actually ran, real agent
    names, and a clean completion summary. No fake thinking, no static steps.

    During the migration period, this also emits a legacy ``process_state``
    event so the old frontend components continue to work.
    """
    from chat.process_step import ProcessFlow

    if not isinstance(flow, ProcessFlow):
        return

    asset_symbol = _guard_request_asset(flow.request_id, flow.asset_symbol)

    # --- Completion Gate ---
    if asset_symbol and flow.request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        if not cs.is_request_active(flow.request_id) and flow.status != "done":
            return

    # --- Emit V2 process_step event ---
    payload = flow.to_event_payload()
    payload["assetSymbol"] = asset_symbol
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)

    # --- Dual-write legacy process_state for backward compat ---
    active_step = flow.active_step
    stage = active_step.label if active_step else (flow.completion_summary or "")
    status_map = {"active": "in_progress", "done": "done", "failed": "failed", "stopped": "stopped"}
    legacy_status = status_map.get(flow.status, "in_progress")

    completed = flow.completed_steps
    total_steps = len(completed) + (1 if active_step else 0)
    progress = int((len(completed) / max(1, total_steps)) * 100) if legacy_status != "done" else 100

    legacy_payload = {
        "event": "process_state",
        "requestId": flow.request_id,
        "requestKind": flow.request_kind,
        "status": legacy_status,
        "progress": progress,
        "assetSymbol": asset_symbol,
        "stage": stage,
        "mode": "expanded",
        "taskHeader": flow.task_header,
        "compactStatus": stage,
        "contextLine": f"Context: {asset_symbol or 'market'} pipeline",
        "expandedSteps": [s.label for s in completed] + ([active_step.label] if active_step else []),
        "widgetAssemblyStates": [s.label for s in completed if s.widget_type],
        "finalCompletion": [flow.completion_summary] if flow.completion_summary else [],
    }
    _buffer_state_event(asset_symbol, legacy_payload)
    await bus.send_state(legacy_payload)

    # --- Update request lifecycle state ---
    if asset_symbol and flow.request_id and legacy_status in ("done", "stopped"):
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        cs.complete_request(flow.request_id)
        try:
            await save_coin_context(asset_symbol)
        except Exception:
            logger.debug("Failed to persist coin context for %s", asset_symbol)


# ---------------------------------------------------------------------------
# Request record emitter (Process UX V2)
# ---------------------------------------------------------------------------


async def emit_request_record(
    flow: Any,
    source_tracker: Any | None,
    widgets_built: list[str],
    start_time: float,
) -> None:
    """Build and emit a unified RequestRecord from a completed ProcessFlow.

    This is called by FlowEmitter.finish() / .fail() to create the
    inspectable process trail that persists in chat history.
    """
    import time as _time

    from chat.process_step import ProcessFlow
    from chat.request_record import RequestRecord, StepRecord, CostBreakdown

    if not isinstance(flow, ProcessFlow):
        return

    asset_symbol = _guard_request_asset(flow.request_id, flow.asset_symbol)

    # Build step records
    steps: list[StepRecord] = []
    for s in flow.completed_steps:
        duration = 0
        if s.started_at and s.completed_at:
            try:
                from datetime import datetime, timezone

                t0 = datetime.fromisoformat(s.started_at)
                t1 = datetime.fromisoformat(s.completed_at)
                duration = int((t1 - t0).total_seconds() * 1000)
            except Exception:
                pass
        steps.append(
            StepRecord(
                id=s.id,
                label=s.label,
                status=s.status,
                agent_name=s.agent_name,
                widget_type=s.widget_type,
                duration_ms=duration,
            )
        )

    # Source data
    sources = []
    agents_used: list[str] = []
    data_mode = "unknown"
    if source_tracker is not None:
        sources = source_tracker.get_sources()
        agents_used = source_tracker.get_agents()
        data_mode = source_tracker.get_data_mode()

    # Also include agents from flow if source_tracker didn't capture them
    if not agents_used and flow.agents_active:
        agents_used = list(flow.agents_active)

    # Cost breakdown
    cost_breakdown = CostBreakdown(
        steps_count=len(steps),
        agents_count=len(agents_used),
        providers_count=len(sources),
        total_tokens=source_tracker.total_tokens if source_tracker else 0,
    )

    # Try to get real billing data from session ledger
    try:
        ledger = list(session.get("credit_ledger", []) or [])
        for entry in reversed(ledger):
            if entry.get("request_id") == flow.request_id and entry.get("event_type") == "charge":
                cost_breakdown.total_credits = entry.get("amount", 0)
                cost_breakdown.base_cost = entry.get("cost", 0)
                break
    except Exception:
        pass

    # Dynamic cost calculation
    try:
        cost_breakdown_dynamic = credit_manager.calculate_dynamic_cost(
            task_type=flow.request_kind,
            sources=sources,
            steps_count=len(steps),
            agents_count=len(agents_used),
        )
        # Use dynamic if no charge was recorded yet
        if cost_breakdown.total_credits == 0:
            cost_breakdown = cost_breakdown_dynamic
    except Exception:
        pass

    duration_ms = int((_time.monotonic() - start_time) * 1000)

    # Stage durations
    stage_durations: dict[str, int] = {}
    for sr in steps:
        if sr.duration_ms:
            stage_durations[sr.id] = sr.duration_ms

    record = RequestRecord(
        request_id=flow.request_id,
        request_kind=flow.request_kind,
        asset_symbol=asset_symbol,
        task_header=flow.task_header,
        steps=steps,
        agents_used=agents_used,
        status=flow.status,
        sources=sources,
        data_mode=data_mode,
        widgets_built=widgets_built,
        credits_charged=cost_breakdown.total_credits,
        cost_breakdown=cost_breakdown,
        started_at=flow.created_at,
        completed_at=RequestRecord.__dataclass_fields__["completed_at"].default_factory(),
        duration_ms=duration_ms,
        stage_durations_ms=stage_durations,
        completion_summary=flow.completion_summary or "",
        final_outcome=flow.completion_summary or "",
    )

    # Emit to frontend
    payload = record.to_dict()
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)

    # Persist in CoinSession
    if asset_symbol:
        try:
            from runtime.session.state import get_coin_session

            cs = get_coin_session(asset_symbol)
            cs.append_request_record(payload)
            await save_coin_context(asset_symbol)
        except Exception:
            logger.debug("Failed to persist request record for %s", asset_symbol)

    logger.info(
        "Request record emitted",
        extra={
            "event": "request_record_emitted",
            "request_id": flow.request_id,
            "request_kind": flow.request_kind,
            "asset": asset_symbol,
            "steps": len(steps),
            "sources": len(sources),
            "agents": len(agents_used),
            "duration_ms": duration_ms,
            "credits": cost_breakdown.total_credits,
        },
    )


# ---------------------------------------------------------------------------
# Flow state emitter (Phase 6: uses typed_session)
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Widget payload helpers
# ---------------------------------------------------------------------------


def _widget_sources(payloads: dict[str, object]) -> dict[str, str]:
    """Extract data source label for each widget payload."""
    result: dict[str, str] = {}
    for key, payload in payloads.items():
        src = ""
        if hasattr(payload, "meta") and hasattr(payload.meta, "data_source"):
            src = payload.meta.data_source or ""
        if not src and hasattr(payload, "__dict__"):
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


# ---------------------------------------------------------------------------
# Pipeline summary emitter (Phase 6: uses typed_session)
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Request meta extraction (Phase 6: uses typed_session)
# ---------------------------------------------------------------------------


def _request_meta(params: dict | None, fallback_kind: str) -> tuple[str, str]:
    source = params or {}
    request_id = str(source.get("__request_id", "")).strip() or uuid.uuid4().hex[:10]
    request_kind = str(source.get("__request_kind", "")).strip() or fallback_kind
    asset_symbol = str(source.get("__asset_symbol", "")).strip().upper()
    if request_id and asset_symbol:
        request_asset_map = ts.request_asset_map
        request_asset_map[request_id] = asset_symbol
        ts.request_asset_map = request_asset_map
    return request_id, request_kind


# ---------------------------------------------------------------------------
# State push helpers (Phase 6: uses typed_session)
# ---------------------------------------------------------------------------


async def send_credits_state(profile: UserProfile) -> None:
    """Emit credits state for static frontend counter."""
    active_asset = ts.asset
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
    setups = ts.trade_setups
    resolved_symbol = (asset_symbol or "").upper()
    if not resolved_symbol:
        active_asset = ts.asset
        resolved_symbol = active_asset.symbol if active_asset else ""
    compact: list[dict[str, Any]] = []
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
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.setup_state = payload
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
    agent: BaseAgent | None = ts.trade_agent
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
# Widget batch helper (Phase 6: accepts WidgetOutput)
# ---------------------------------------------------------------------------


class WidgetBatch:
    """Collect multiple widgets and send them in a single assistant message."""

    def __init__(self) -> None:
        self._widgets: list[tuple[str, str, str]] = []  # (html, widget_type, asset)
        self._lines: list[str] = []

    def add_widget(
        self, html: str | WidgetOutput, widget_type: str = "", asset: str = ""
    ) -> None:
        # Phase 6: Accept WidgetOutput
        if isinstance(html, WidgetOutput):
            wo = html
            html = wo.html
            widget_type = widget_type or wo.widget_type
            asset = asset or wo.asset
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
