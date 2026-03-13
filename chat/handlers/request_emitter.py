"""Request & process state emission.

Extracted from ``state_emitters.py`` in Phase 2 architecture split.
Handles: send_request_state, send_process_state, emit_process_step_event,
complete_request_lifecycle, emit_request_record.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from chat.handlers.constants import _EXPANDED_KINDS, _PROCESS_STANDARD
from chat.handlers.emitter_common import (
    _buffer_state_event,
    _guard_request_asset,
    logger,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from runtime.session.bindings import typed_session as ts
from runtime.session.state import credit_manager, mcp, save_coin_context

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
# Request state emitter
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
    """Emit request progress state via hidden tool step payload."""
    resolved_symbol = (asset_symbol or "").upper()
    request_asset_map = ts.request_asset_map

    if request_id and not resolved_symbol:
        resolved_symbol = str(request_asset_map.get(request_id, "")).upper()
    if not resolved_symbol:
        active_asset = ts.asset
        resolved_symbol = active_asset.symbol if active_asset else ""
    resolved_symbol = _guard_request_asset(request_id, resolved_symbol)

    if resolved_symbol and request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        if status == "in_progress" and cs.active_request_id != request_id:
            if cs.active_request_id is None or cs.completion_state == "done":
                cs.start_request(request_id)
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

    if resolved_symbol and request_id and status in ("done", "stopped"):
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved_symbol)
        cs.complete_request(request_id)

    if resolved_symbol and status in ("done", "stopped"):
        try:
            await save_coin_context(resolved_symbol)
        except Exception:
            logger.debug("Failed to persist coin context for %s", resolved_symbol)

    try:
        from chat.persistence_v2 import persist_request_state

        await persist_request_state(
            request_id=request_id,
            request_kind=request_kind,
            stage=stage,
            status=status,
            progress=max(0, min(100, progress)),
            asset_symbol=resolved_symbol,
        )
    except Exception:
        logger.debug("Failed to persist request_state for %s", request_id)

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
# Process state emitter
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

    if asset_symbol and request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        if not cs.is_request_active(request_id) and status != "done":
            logger.debug("Completion gate blocked process_state for %s", request_id)
            return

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
# Process step emitter (V2)
# ---------------------------------------------------------------------------


async def emit_process_step_event(flow: Any) -> None:
    """Emit a ``process_step`` event from a ProcessFlow object."""
    from chat.process_step import ProcessFlow

    if not isinstance(flow, ProcessFlow):
        return

    asset_symbol = _guard_request_asset(flow.request_id, flow.asset_symbol)

    if asset_symbol and flow.request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(asset_symbol)
        if not cs.is_request_active(flow.request_id) and flow.status != "done":
            return

    payload = flow.to_event_payload()
    payload["assetSymbol"] = asset_symbol
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)


# ---------------------------------------------------------------------------
# Request lifecycle completion
# ---------------------------------------------------------------------------


async def complete_request_lifecycle(request_id: str, asset_symbol: str) -> None:
    """Mark request as completed in the CoinSession and persist."""
    resolved = (asset_symbol or "").upper()
    if not resolved or not request_id:
        return
    try:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved)
        cs.complete_request(request_id)
        await save_coin_context(resolved)
    except Exception:
        logger.debug("Failed to complete request lifecycle for %s/%s", resolved, request_id)


# ---------------------------------------------------------------------------
# Request record emitter
# ---------------------------------------------------------------------------


async def emit_request_record(
    flow: Any,
    source_tracker: Any | None,
    widgets_built: list[str],
    start_time: float,
    *,
    outcome: str = "",
) -> None:
    """Build and emit a unified RequestRecord from a completed ProcessFlow."""
    import time as _time

    from chat.process_step import ProcessFlow
    from chat.request_record import CostBreakdown, RequestRecord, StepRecord

    if not isinstance(flow, ProcessFlow):
        return

    asset_symbol = _guard_request_asset(flow.request_id, flow.asset_symbol)

    steps: list[StepRecord] = []
    for s in flow.completed_steps:
        duration = 0
        if s.started_at and s.completed_at:
            try:
                from datetime import datetime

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

    sources = []
    agents_used: list[str] = []
    data_mode = "unknown"
    if source_tracker is not None:
        sources = source_tracker.get_sources()
        agents_used = source_tracker.get_agents()
        data_mode = source_tracker.get_data_mode()

    if not agents_used and flow.agents_active:
        agents_used = list(flow.agents_active)

    cost_breakdown = CostBreakdown(
        steps_count=len(steps),
        agents_count=len(agents_used),
        providers_count=len(sources),
        total_tokens=source_tracker.total_tokens if source_tracker else 0,
    )

    try:
        cost_breakdown = credit_manager.calculate_dynamic_cost(
            task_type=flow.request_kind,
            sources=sources,
            steps_count=len(steps),
            agents_count=len(agents_used),
        )
    except Exception:
        pass

    try:
        ledger = list(session.get("credit_ledger", []) or [])
        for entry in reversed(ledger):
            if entry.get("request_id") == flow.request_id and entry.get("event_type") == "charge":
                cost_breakdown.total_credits = entry.get("amount", 0)
                cost_breakdown.base_cost = entry.get("cost", 0)
                break
    except Exception:
        pass

    duration_ms = int((_time.monotonic() - start_time) * 1000)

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
        final_outcome=outcome or "",
    )

    payload = record.to_dict()
    _buffer_state_event(asset_symbol, payload)
    await bus.send_state(payload)

    try:
        from chat.persistence_v2 import persist_request_record

        await persist_request_record(payload, asset_symbol=asset_symbol)
    except Exception:
        logger.debug("Failed to persist request_record for %s", flow.request_id)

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
