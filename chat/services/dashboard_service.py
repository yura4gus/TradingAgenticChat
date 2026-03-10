"""Dashboard handler — progressive widget streaming."""

from __future__ import annotations

import time
import uuid

from agents.base import BaseAgent
from chat.handlers.constants import STAGE_LABELS
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    _request_meta,
    _widget_completeness,
    _widget_sources,
    send_flow_state,
    send_pipeline_summary,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.session_state import mcp, save_coin_context
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_flow_pressure_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_quick_stats_html,
    render_whale_tracker_html,
)

logger = get_logger(__name__)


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
