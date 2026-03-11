"""Portfolio handlers — portfolio analysis, rebalance, risk warning, risk overview.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

import time

from activities.llm_summary import generate_and_send_summary, generate_summary_if_available
from activities.risk_data import fetch_risk_warning
from activities.widget_assembly import finalize_pipeline_run, handle_pipeline_error
from chat.handlers.constants import STAGE_LABELS
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    WidgetBatch,
    _request_meta,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.state import mcp
from chat.widget_contracts import validate_widget_payload
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_portfolio_analysis_html,
    render_risk_warning_html,
)


async def handle_portfolio_analysis(asset: Asset, profile: UserProfile, params: dict):
    """Template: analyze my portfolio."""
    async with handler_span("portfolio_analysis", asset, params, fallback_kind="portfolio_analysis") as ctx:
        await send_request_state(
            STAGE_LABELS["collecting"],
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        await bus.send_step_output("Portfolio Analysis", "Analyzing portfolio...")
        card = await mcp.get_portfolio_analysis(profile.user_id)

        await send_request_state(
            STAGE_LABELS["preparing_portfolio"],
            progress=60,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        batch = WidgetBatch()
        html = render_portfolio_analysis_html(card)
        await send_request_state(
            "Building portfolio widget",
            progress=78,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        batch.add_widget(html, "PORTFOLIO_ANALYSIS")

        summary = await generate_summary_if_available(
            mcp, "PORTFOLIO_ANALYSIS", "PORTFOLIO", card.model_dump()
        )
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
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_rebalance(asset: Asset, profile: UserProfile, params: dict):
    """Template: rebalance portfolio."""
    async with handler_span("rebalance", asset, params, fallback_kind="rebalance") as ctx:
        await send_request_state(
            "Preparing rebalance",
            progress=35,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await handle_portfolio_analysis(
            asset,
            profile,
            {"__request_id": ctx.request_id, "__request_kind": ctx.request_kind},
        )
        await bus.send_message("Rebalance execution via OKX DEX — coming in next release.")
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_risk_warning(asset, profile: UserProfile = None, params: dict = None):
    """Show risk warnings for current positions."""
    async with handler_span("risk_warning", asset if isinstance(asset, Asset) else None, params, fallback_kind="risk") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        await send_request_state(
            "Collecting context",
            progress=30,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )

        if mcp.has_llm_research:
            await send_request_state(
                "AI analyzing risk",
                progress=55,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
            )

        warning = await fetch_risk_warning(mcp, symbol)
        warning = validate_widget_payload("RISK_WARNING", warning)
        html = render_risk_warning_html(warning)
        await send_widget(html, "RISK_WARNING", symbol)

        await generate_and_send_summary(mcp, "RISK_WARNING", symbol, warning.__dict__)

        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )


async def handle_risk_overview(asset: Asset, profile: UserProfile, params: dict):
    """Template: risk overview — portfolio + risk warnings."""
    async with handler_span("risk_overview", asset, params, fallback_kind="risk_overview") as ctx:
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
            await handle_pipeline_error("risk_overview", asset.symbol, exc)
            return

        card = run.widget_payloads.get("PORTFOLIO_ANALYSIS")

        if card is not None:
            card = validate_widget_payload("PORTFOLIO_ANALYSIS", card)
            await send_request_state(
                stage_by_widget.get("PORTFOLIO_ANALYSIS", "Building portfolio analysis"),
                progress=45,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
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
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        warning = await fetch_risk_warning(mcp, asset.symbol)
        warning = validate_widget_payload("RISK_WARNING", warning)
        await send_widget(render_risk_warning_html(warning), "RISK_WARNING", asset.symbol)

        assembly_ms = int((time.perf_counter() - t_asm) * 1000)
        await finalize_pipeline_run(
            run,
            "risk_overview",
            asset.symbol,
            assembly_ms,
            extra_payloads={"RISK_WARNING": warning},
        )
