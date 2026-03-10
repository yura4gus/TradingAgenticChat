"""Portfolio handlers — portfolio analysis, rebalance, risk warning, risk overview."""

from __future__ import annotations

import time
import uuid

from chat.handlers.constants import STAGE_LABELS
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    WidgetBatch,
    _request_meta,
    _widget_completeness,
    _widget_sources,
    send_pipeline_summary,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from chat.session_state import mcp, save_coin_context
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_portfolio_analysis_html,
    render_risk_warning_html,
)

logger = get_logger(__name__)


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
