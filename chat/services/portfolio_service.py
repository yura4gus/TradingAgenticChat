"""Portfolio handlers — portfolio analysis, rebalance, risk warning, risk overview.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

import time

from activities.llm_summary import generate_and_send_summary, generate_summary_if_available
from activities.process_flow import process_flow
from activities.risk_data import fetch_risk_warning
from activities.widget_assembly import finalize_pipeline_run, handle_pipeline_error
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    WidgetBatch,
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
        async with process_flow(ctx.request_id, ctx.request_kind, asset.symbol) as flow:
            await flow.step("portfolio")
            card = await mcp.get_portfolio_analysis(profile.user_id)
            await flow.complete("portfolio")

            await flow.step("analyzing")
            batch = WidgetBatch()
            html = render_portfolio_analysis_html(card)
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
            await flow.complete("analyzing", widget_type="PORTFOLIO_ANALYSIS")

            from chat.outcome_builder import build_portfolio_outcome
            await flow.finish("Portfolio ready", outcome=build_portfolio_outcome(asset.symbol, card))


async def handle_rebalance(asset: Asset, profile: UserProfile, params: dict):
    """Template: rebalance portfolio."""
    async with handler_span("rebalance", asset, params, fallback_kind="rebalance") as ctx:
        await handle_portfolio_analysis(
            asset,
            profile,
            {"__request_id": ctx.request_id, "__request_kind": ctx.request_kind},
        )
        await bus.send_message("Rebalance execution via OKX DEX — coming in next release.")


async def handle_risk_warning(asset, profile: UserProfile = None, params: dict = None):
    """Show risk warnings for current positions."""
    async with handler_span("risk_warning", asset if isinstance(asset, Asset) else None, params, fallback_kind="risk") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        async with process_flow(ctx.request_id, ctx.request_kind, symbol) as flow:
            await flow.step("snapshot")
            warning = await fetch_risk_warning(mcp, symbol)
            warning = validate_widget_payload("RISK_WARNING", warning)
            await flow.complete("snapshot")

            await flow.step("risk")
            html = render_risk_warning_html(warning)
            await send_widget(html, "RISK_WARNING", symbol)
            await flow.complete("risk", widget_type="RISK_WARNING")

            await generate_and_send_summary(mcp, "RISK_WARNING", symbol, warning.__dict__)

            # #8: Deterministic outcome
            from chat.outcome_builder import build_risk_outcome
            await flow.finish("Risk warning ready", outcome=build_risk_outcome(symbol, warning))


async def handle_risk_overview(asset: Asset, profile: UserProfile, params: dict):
    """Template: risk overview — portfolio + risk warnings."""
    async with handler_span("risk_overview", asset, params, fallback_kind="risk_overview") as ctx:
        async with process_flow(ctx.request_id, ctx.request_kind, asset.symbol) as flow:
            plan = chat_pipeline.planner.build("risk_overview")

            await flow.step("snapshot")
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
            await flow.complete("snapshot")

            card = run.widget_payloads.get("PORTFOLIO_ANALYSIS")
            if card is not None:
                card = validate_widget_payload("PORTFOLIO_ANALYSIS", card)
                await flow.step("portfolio")
                await send_widget(render_portfolio_analysis_html(card), "PORTFOLIO_ANALYSIS", asset.symbol)
                await flow.complete("portfolio", widget_type="PORTFOLIO_ANALYSIS")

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

            await flow.step("risk")
            warning = await fetch_risk_warning(mcp, asset.symbol)
            warning = validate_widget_payload("RISK_WARNING", warning)
            await send_widget(render_risk_warning_html(warning), "RISK_WARNING", asset.symbol)
            await flow.complete("risk", widget_type="RISK_WARNING")

            assembly_ms = int((time.perf_counter() - t_asm) * 1000)
            await finalize_pipeline_run(
                run,
                "risk_overview",
                asset.symbol,
                assembly_ms,
                extra_payloads={"RISK_WARNING": warning},
            )

            from chat.outcome_builder import build_risk_overview_outcome
            await flow.finish("Risk overview ready", outcome=build_risk_overview_outcome(asset.symbol, card, warning))
