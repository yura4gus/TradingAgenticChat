"""Trade handlers — trade plan, pre-trade, daily alpha, ideas, confirm, cancel.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

import time

from activities.llm_summary import fetch_with_llm_fallback, generate_summary_if_available
from activities.trade_setup import build_confirm_data, store_trade_setup
from activities.widget_assembly import finalize_pipeline_run, handle_pipeline_error
from agents.base import BaseAgent
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    WidgetBatch,
    _request_meta,
    send_flow_state,
    send_request_state,
    send_setup_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import handler_span
from runtime.session.adapter import session
from runtime.session.state import mcp, save_coin_context
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_confirm_html,
    render_idea_card_html,
    render_market_mood_html,
    render_setup_card_html,
    render_snapshot_html,
)
from workflows.trade_plan_workflow import run_trade_plan

logger = get_logger(__name__)


async def handle_daily_alpha(asset: Asset, profile: UserProfile, params: dict):
    """Template: today's alpha / daily brief."""
    async with handler_span("daily_alpha", asset, params, fallback_kind="daily_alpha") as ctx:
        await send_request_state(
            "Building market mood",
            progress=45,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await bus.send_step_output("Market Mood", "Fetching market mood...")
        mood_card = await mcp.get_market_mood(asset.symbol)
        await send_widget(render_market_mood_html(mood_card), "MARKET_MOOD", asset.symbol)

        await send_request_state(
            "Building trade setup",
            progress=70,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        await handle_trade_plan(
            asset,
            profile,
            {"__request_id": ctx.request_id, "__request_kind": "trade_setup", "__asset_symbol": asset.symbol},
        )


async def handle_trade_plan(asset: Asset, profile: UserProfile, params: dict | None = None):
    """Generate and display a trade plan using persona-based agent.

    V7.0 flow: Setup Card → Confirm → Execute
    """
    async with handler_span("trade_plan", asset, params, fallback_kind="trade_setup") as ctx:
        await send_flow_state("setup_flow", asset_symbol=asset.symbol, context="building trade setup")
        await send_request_state(
            "Request accepted",
            progress=5,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )

        result = await run_trade_plan(asset, profile, ctx.request_id, ctx.request_kind)
        if not result.success:
            return

        await send_request_state(
            "Trade setup ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )


async def handle_trade_ideas(asset: Asset, profile: UserProfile = None, params: dict = None):
    """Show AI-generated trade ideas."""
    async with handler_span("trade_ideas", asset, params, fallback_kind="trade_ideas") as ctx:
        symbol = asset.symbol if isinstance(asset, Asset) else asset
        await send_request_state(
            "Collecting context",
            progress=30,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )

        if mcp.has_llm_research:
            await send_request_state(
                "AI generating trade ideas",
                progress=55,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
            )

        from widgets.html.idea_card import IdeaData

        idea = await fetch_with_llm_fallback(
            mcp,
            "IDEA_CARD",
            symbol,
            "IDEA_CARD",
            f"Generate a realistic trade idea for {symbol} based on current market conditions.",
            IdeaData,
            lambda: MockScenarios(asset=symbol).idea_data(),
        )

        html = render_idea_card_html(idea)
        batch = WidgetBatch()
        batch.add_widget(html, "IDEA_CARD", symbol)

        summary = await generate_summary_if_available(mcp, "IDEA_CARD", symbol, idea.__dict__) or ""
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
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
        )


async def handle_pre_trade(asset: Asset, profile: UserProfile, params: dict):
    """Template: pre-trade analysis — snapshot + trade plan."""
    async with handler_span("pre_trade", asset, params, fallback_kind="pre_trade") as ctx:
        await send_flow_state("setup_flow", asset_symbol=asset.symbol, context="pre-trade package")
        await send_request_state(
            "Collecting context",
            progress=10,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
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
            await handle_pipeline_error("pre_trade", asset.symbol, exc)
            return

        snapshot = run.widget_payloads.get("SNAPSHOT")
        trade_plan_data = run.widget_payloads.get("SETUP")
        if snapshot is None or trade_plan_data is None:
            await bus.send_message("Pre-trade pipeline failed to produce required outputs.")
            return

        snapshot = validate_widget_payload("SNAPSHOT", snapshot)
        trade_plan_data = validate_widget_payload("SETUP", trade_plan_data)

        session.set("last_snapshot", snapshot)
        session.set("pending_plan", trade_plan_data)
        await store_trade_setup(trade_plan_data, asset.symbol)

        await send_request_state(
            stage_by_widget.get("SNAPSHOT", "Building context snapshot"),
            progress=40,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(render_snapshot_html(snapshot), "SNAPSHOT", asset.symbol)

        await send_request_state(
            stage_by_widget.get("SETUP", "Building setup card"),
            progress=72,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(render_setup_card_html(trade_plan_data, profile), "SETUP", asset.symbol)

        await send_request_state(
            stage_by_widget.get("CONFIRM", "Building confirmation card"),
            progress=88,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )

        confirm_data = build_confirm_data(trade_plan_data, profile)
        confirm_data = validate_widget_payload("CONFIRM", confirm_data)
        await send_widget(render_confirm_html(confirm_data), "CONFIRM", asset.symbol)

        actions = [
            {
                "name": "confirm_execute",
                "label": "Confirm & Execute",
                "payload": {"value": trade_plan_data.plan_id},
                "tooltip": "Send this plan to the financial layer for execution",
            },
            {
                "name": "show_trace",
                "label": "Show Decision Trace",
                "payload": {"value": trade_plan_data.plan_id},
                "tooltip": "See why the agent chose this setup",
            },
            {
                "name": "cancel_plan",
                "label": "Cancel",
                "payload": {"value": trade_plan_data.plan_id},
                "tooltip": "Discard this plan",
            },
        ]
        await bus.ask_action(
            "**Pre-trade package ready.** Review snapshot and setup, then confirm or cancel.",
            actions,
        )

        assembly_ms = int((time.perf_counter() - t_asm) * 1000)
        summary_payloads = {"CONFIRM": confirm_data}
        await finalize_pipeline_run(
            run, "pre_trade", asset.symbol, assembly_ms, extra_payloads=summary_payloads
        )

        await send_request_state(
            "Pre-trade ready",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_setup_state(asset.symbol)


async def handle_confirm_execute_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: confirm pending plan execution."""
    async with handler_span("confirm_execute", asset, params, fallback_kind="execution") as ctx:
        await send_request_state(
            "Preparing execution",
            progress=35,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        plan = session.get("pending_plan")
        if not plan:
            await bus.send_message("No pending plan to execute. Try asking for a trade setup first.")
            await send_request_state(
                "Done",
                status="done",
                progress=100,
                request_kind=ctx.request_kind,
                request_id=ctx.request_id,
                asset_symbol=asset.symbol,
            )
            return

        html = render_confirm_html(plan)
        await send_request_state(
            "Building confirm widget",
            progress=80,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )
        await send_widget(html, "CONFIRM", asset.symbol)
        await send_request_state(
            "Done",
            status="done",
            progress=100,
            request_kind=ctx.request_kind,
            request_id=ctx.request_id,
            asset_symbol=asset.symbol,
        )


async def handle_cancel_orders_template(asset: Asset, profile: UserProfile, params: dict):
    """Template: cancel orders for an asset."""
    async with handler_span("cancel_orders", asset, params, fallback_kind="orders") as ctx:
        token = (params or {}).get("token", asset.symbol).upper()
        from chat.services.orders_service import handle_orders_status

        await handle_orders_status(asset, profile, params)
        await bus.send_message(f"Order cancellation for {token} — coming in next release.")


async def handle_analysis_only(asset: Asset, profile: UserProfile, params: dict):
    """Template: analysis-only mode — snapshot without execution."""
    async with handler_span("analysis_only", asset, params, fallback_kind="analyze") as ctx:
        from chat.services.analysis_service import handle_analyze as _handle_analyze

        await _handle_analyze(
            asset,
            profile,
            {"__request_id": ctx.request_id, "__request_kind": ctx.request_kind},
        )
        await bus.send_message(
            "Analysis complete. This is **analysis-only mode** — "
            "no orders will be placed.\n\n"
            "Export or save these levels for your own execution."
        )
