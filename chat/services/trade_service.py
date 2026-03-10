"""Trade handlers — trade plan, pre-trade, daily alpha, ideas, confirm, cancel."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from agents.base import BaseAgent
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    _request_meta,
    _widget_completeness,
    send_flow_state,
    send_pipeline_summary,
    send_request_state,
    send_setup_state,
    send_widget,
    WidgetBatch,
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
    render_confirm_html,
    render_idea_card_html,
    render_market_mood_html,
    render_setup_card_html,
    render_snapshot_html,
)

logger = get_logger(__name__)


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
    from chat.services.orders_service import handle_orders_status

    await handle_orders_status(asset, profile, params)
    await bus.send_message(f"Order cancellation for {token} — coming in next release.")


async def handle_analysis_only(asset: Asset, profile: UserProfile, params: dict):
    """Template: analysis-only mode — snapshot without execution."""
    request_id, request_kind = _request_meta(params, "analyze")
    from chat.services.analysis_service import handle_analyze as _handle_analyze

    await _handle_analyze(
        asset,
        profile,
        {"__request_id": request_id, "__request_kind": request_kind},
    )
    await bus.send_message(
        "Analysis complete. This is **analysis-only mode** — "
        "no orders will be placed.\n\n"
        "Export or save these levels for your own execution."
    )
