"""Domain handlers — all handle_* functions and TEMPLATE_HANDLERS mapping.

Business logic for each command: fetch data, render widgets, emit state.
Extracted from ``chat/handlers.py`` in Phase 3.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone

from agents.base import BaseAgent
from chat.billing import run_billed
from chat.handlers.constants import STAGE_LABELS
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    WidgetBatch,
    _guard_request_asset,
    _request_meta,
    _widget_completeness,
    _widget_sources,
    check_credits,
    send_flow_state,
    send_llm_state,
    send_pipeline_summary,
    send_request_state,
    send_setup_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.session_state import (
    KNOWN_ASSETS,
    mcp,
    save_coin_context,
    update_profile,
)
from chat.widget_contracts import validate_widget_payload
from context.snapshot import build_snapshot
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
        asset_symbol=asset.symbol,
    )
    await bus.send_step_output("Market Mood", "Fetching market mood...")
    mood_card = await mcp.get_market_mood(asset.symbol)
    await send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", asset.symbol)

    await send_request_state(
        "Building trade setup",
        progress=70,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
    )

    await handle_trade_plan(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": "trade_setup", "__asset_symbol": asset.symbol},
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
        asset_symbol=asset.symbol,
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
        "Portfolio ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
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
    """Handle free-form messages by interpreting intent."""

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
    manage_keywords = ["take profit", "stop", "close", "exit", "move", "tp", "sl"]

    lowered = text.lower()
    request_id, request_kind = _request_meta(params, "follow_up")
    token_match = re.search(r"\b(btc|eth|sol|bnb|arb)\b", lowered)
    target_asset = KNOWN_ASSETS.get(token_match.group(1).upper(), asset) if token_match else asset
    pending_plan = session.get("pending_plan")
    setups: dict = session.get("trade_setups", {}) or {}
    positions: dict = session.get("positions", {}) or {}

    def _match(keywords: list[str]) -> bool:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                return True
        return False

    # Help is now handled by the command router before reaching NL fallback.
    from chat.intent_router import is_help_query

    if is_help_query(text):
        from chat.help import build_catalog_tuples
        from widgets.html import render_command_catalog_html

        token = asset.symbol
        commands = build_catalog_tuples(token)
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
# Template adapter handlers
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
        "Profile ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
        asset_symbol=asset.symbol,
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
