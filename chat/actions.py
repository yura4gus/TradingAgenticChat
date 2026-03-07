"""Chainlit action callbacks — extracted from app.py.

All @cl.action_callback handlers live here: confirm/cancel plans,
position management, quick actions, dashboard, setup generation, etc.
"""

from __future__ import annotations

import chainlit as cl

from chat.handlers import (
    WidgetBatch,
    check_credits,
    handle_dashboard,
    handle_trade_plan,
    send_asset_state,
    send_credits_state,
    send_widget,
)
from chat.session_state import (
    KNOWN_ASSETS,
    credit_manager,
    init_session_services,
    mcp,
    restore_coin_context,
    save_coin_context,
    template_registry,
    update_profile,
)
from context.snapshot import build_snapshot
from execution.financial_layer import FinancialLayer
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_decision_trace_html,
    render_position_status_html,
    render_risk_warning_html,
    render_trade_receipt_html,
)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Quick action callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("set_asset_context")
async def on_set_asset_context(action: cl.Action):
    """Switch active server-side asset context without generating chat messages."""
    symbol = str(action.payload.get("value", "")).upper()
    if symbol not in KNOWN_ASSETS:
        return

    prev_asset: Asset | None = cl.user_session.get("asset")
    if prev_asset and prev_asset.symbol in KNOWN_ASSETS and prev_asset.symbol != symbol:
        await save_coin_context(prev_asset.symbol)

    init_session_services(KNOWN_ASSETS[symbol])
    await restore_coin_context(symbol)

    profile: UserProfile = cl.user_session.get("profile")
    if profile:
        await send_credits_state(profile)
    await send_asset_state(KNOWN_ASSETS[symbol])


@cl.action_callback("show_dashboard")
async def on_show_dashboard(action: cl.Action):
    """V7.0: Show auto-widget dashboard for a token."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if profile and asset:
        await handle_dashboard(asset, profile)


async def _handle_quick_action(action: cl.Action):
    """Handle quick action button clicks from welcome state."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        return

    action_value = action.payload.get("value", "")
    logger.info(
        "Quick action triggered",
        extra={"event": "action_callback", "action": action_value},
    )

    if action.name == "qa_daily_alpha":
        if not await check_credits(profile, "trade_plan"):
            return
        await handle_trade_plan(asset, profile)
        profile = credit_manager.spend(profile, "trade_plan")
        await update_profile(profile)
        await send_credits_state(profile)
        return

    template = template_registry.get(action_value)
    if template:
        await _execute_template(template, {}, asset, profile)


# Register all quick action variants (each has a unique name for frontend dedup)
@cl.action_callback("quick_action")
async def on_quick_action(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_sentiment")
async def on_qa_sentiment(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_whale_tracker")
async def on_qa_whale_tracker(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_daily_alpha")
async def on_qa_daily_alpha(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_btc_analysis")
async def on_qa_btc_analysis(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_trade_ideas")
async def on_qa_trade_ideas(action: cl.Action):
    await _handle_quick_action(action)


@cl.action_callback("qa_compare")
async def on_qa_compare(action: cl.Action):
    await _handle_quick_action(action)


# ---------------------------------------------------------------------------
# Confirm / Cancel plan
# ---------------------------------------------------------------------------


@cl.action_callback("confirm_execute")
async def on_confirm_execute(action: cl.Action):
    """V7.0: Confirm → Execute → Trade Receipt → Position Management."""
    profile: UserProfile = cl.user_session.get("profile")
    if not profile:
        await cl.Message(content="Session expired. Please refresh.").send()
        return

    if credit_manager.requires_deposit(profile, "confirm_execute"):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    plan = cl.user_session.get("pending_plan")
    if not plan or plan.plan_id != action.payload.get("value", ""):
        await cl.Message(content="Plan not found or expired.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return

    logger.info(
        "Executing trade plan",
        extra={"event": "action_callback", "action": "confirm_execute", "asset": plan.asset},
    )

    async with cl.Step(name="Execution", type="tool") as step:
        step.output = "Sending orders to financial layer..."
        position = await financial_layer.execute_plan(plan)

    logger.info(
        "Plan executed",
        extra={
            "event": "plan_executed",
            "position_id": position.position_id,
            "asset": plan.asset,
        },
    )

    positions: dict = cl.user_session.get("positions", {})
    positions[position.position_id] = position
    cl.user_session.set("positions", positions)
    cl.user_session.set("pending_plan", None)
    await save_coin_context()

    # Show receipt + position status in a single assistant message
    mock = MockScenarios(asset=plan.asset)
    receipt = mock.trade_receipt(plan)
    receipt.position_id = position.position_id
    receipt_html = render_trade_receipt_html(receipt)
    pos_html = render_position_status_html(position)

    actions = [
        cl.Action(
            name="check_position",
            label="Refresh Status",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="move_stop_be",
            label="Stop -> Breakeven",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="partial_close",
            label="Close 50%",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="show_risk_warning",
            label="Risk Check",
            payload={"value": position.position_id},
        ),
        cl.Action(
            name="cancel_position",
            label="Cancel All",
            payload={"value": position.position_id},
        ),
    ]

    batch = WidgetBatch()
    batch.add_widget(receipt_html, "TRADE_RECEIPT", plan.asset)
    batch.add_widget(pos_html, "POSITION_STATUS", plan.asset)
    batch.add_note("**Position is live.** Use the buttons below to manage it.")
    await batch.send(actions=actions)


@cl.action_callback("show_trace")
async def on_show_trace(action: cl.Action):
    """Show decision trace for a plan."""
    asset: Asset = cl.user_session.get("asset")
    plan = cl.user_session.get("pending_plan")

    if not asset or not plan:
        await cl.Message(content="No active plan to trace.").send()
        return

    mock = MockScenarios(asset=asset.symbol)
    trace = mock.decision_trace(plan)
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", asset.symbol)


@cl.action_callback("show_risk_warning")
async def on_show_risk_warning(action: cl.Action):
    """Show risk warning for a position."""
    asset: Asset = cl.user_session.get("asset")
    if not asset:
        await cl.Message(content="No active asset. Please select a token.").send()
        return
    mock = MockScenarios(asset=asset.symbol)
    warning = mock.risk_warning()
    warning.position_id = action.payload.get("value", "")
    html = render_risk_warning_html(warning)
    await send_widget(html, "RISK_WARNING", asset.symbol)


@cl.action_callback("cancel_plan")
async def on_cancel_plan(action: cl.Action):
    cl.user_session.set("pending_plan", None)
    await save_coin_context()
    await cl.Message(content="Trade plan cancelled.").send()


@cl.action_callback("dismiss")
async def on_dismiss(action: cl.Action):
    pass


@cl.action_callback("generate_setup")
async def on_generate_setup(action: cl.Action):
    """V7.0: Generate setup from dashboard data."""
    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        return
    if not await check_credits(profile, "trade_plan"):
        return
    await handle_trade_plan(asset, profile)
    # Spend credits only AFTER successful execution
    profile = credit_manager.spend(profile, "trade_plan")
    await update_profile(profile)
    await send_credits_state(profile)


@cl.action_callback("apply_setup")
async def on_apply_setup(action: cl.Action):
    """Apply a setup from the global feed to generate a trade plan."""
    profile: UserProfile = cl.user_session.get("profile")
    asset_symbol = action.payload.get("value", "")
    asset = KNOWN_ASSETS.get(asset_symbol)
    if asset and profile:
        await handle_trade_plan(asset, profile)


# ---------------------------------------------------------------------------
# Position management callbacks
# ---------------------------------------------------------------------------


@cl.action_callback("check_position")
async def on_check_position(action: cl.Action):
    from agents.position_agent import PositionAgent

    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    profile: UserProfile = cl.user_session.get("profile")
    asset: Asset = cl.user_session.get("asset")
    if not profile or not asset:
        await cl.Message(content="Session expired. Please refresh.").send()
        return

    position_agent: PositionAgent = cl.user_session.get("position_agent")
    if not position_agent:
        await cl.Message(content="Position agent not initialized.").send()
        return

    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
        mcp=mcp,
    )
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action_value] = position
    await save_coin_context()

    html = render_position_status_html(position)
    await send_widget(html, "POSITION_STATUS", asset.symbol)


@cl.action_callback("move_stop_be")
async def on_move_stop_breakeven(action: cl.Action):
    action_value = action.payload.get("value", "")
    positions: dict = cl.user_session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await cl.Message(content="Position not found.").send()
        return

    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    async with cl.Step(name="Modify Stop", type="tool") as step:
        step.output = f"Moving stop to breakeven (${position.entry_avg:,.2f})..."
        result = await financial_layer.modify_stop(action_value, position.entry_avg)

    await cl.Message(
        content=(
            f"Stop-loss moved to breakeven: **${position.entry_avg:,.2f}**\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()


@cl.action_callback("partial_close")
async def on_partial_close(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    async with cl.Step(name="Partial Close", type="tool") as step:
        step.output = "Closing 50% of position..."
        result = await financial_layer.partial_close(action_value, 50.0)

    await cl.Message(
        content=(
            f"Partial close executed: **50%** of position\n"
            f"Status: {result.get('status', 'unknown')}"
        )
    ).send()


@cl.action_callback("cancel_position")
async def on_cancel_position(action: cl.Action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = cl.user_session.get("financial_layer")
    if not financial_layer:
        await cl.Message(content="Financial layer not initialized.").send()
        return
    async with cl.Step(name="Cancel Orders", type="tool") as step:
        step.output = "Cancelling all orders..."
        result = await financial_layer.cancel_orders(action_value)

    positions: dict = cl.user_session.get("positions", {})
    if action_value in positions:
        del positions[action_value]
        cl.user_session.set("positions", positions)
    await save_coin_context()

    await cl.Message(
        content=f"All orders cancelled.\nStatus: {result.get('status', 'unknown')}"
    ).send()


# ---------------------------------------------------------------------------
# Template executor (used by on_quick_action and on_message)
# ---------------------------------------------------------------------------


async def _execute_template(template, params: dict, asset: Asset, profile: UserProfile):
    """Execute a use case template with credit checks and access control."""
    from chat.handlers import TEMPLATE_HANDLERS

    if template.requires_deposit and credit_manager.requires_deposit(profile, template.credit_cost):
        await cl.Message(content=credit_manager.render_deposit_prompt()).send()
        return

    if not await check_credits(profile, template.credit_cost):
        return

    handler = TEMPLATE_HANDLERS.get(template.name)
    if not handler:
        await cl.Message(content=f"Template `{template.name}` is not yet implemented.").send()
        return

    await handler(asset, profile, params)

    # Spend credits only AFTER successful execution
    profile = credit_manager.spend(profile, template.credit_cost)
    logger.info(
        "Template executed, credits spent",
        extra={
            "event": "credit_spent",
            "template": template.name,
            "cost": template.credit_cost,
            "balance": profile.credits_balance,
        },
    )
    await update_profile(profile)
    await send_credits_state(profile)

    if profile.credits_balance <= 5 and profile.credits_balance > 0:
        if profile.deposit_amount_usd < 100:
            await cl.Message(content=credit_manager.render_first_value_prompt(profile)).send()
    elif profile.credits_balance <= 0:
        await cl.Message(content=credit_manager.render_exhausted_prompt(profile)).send()


# Re-export for use in app.py router
execute_template = _execute_template
