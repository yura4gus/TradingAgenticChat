"""Analysis handlers — analyze, snapshot, quick research, compare."""

from __future__ import annotations

import time
import uuid

from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    _request_meta,
    _widget_completeness,
    _widget_sources,
    send_pipeline_summary,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.session_state import mcp, save_coin_context
from chat.widget_contracts import validate_widget_payload
from context.snapshot import build_snapshot
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_compare_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_snapshot_html,
)

logger = get_logger(__name__)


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
