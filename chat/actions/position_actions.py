"""Position management callbacks."""

from __future__ import annotations

import uuid

from chat.action_registry import registry
from chat.handlers import send_request_state, send_widget
from chat.message_bus import bus
from runtime.session.adapter import session
from runtime.session.state import mcp, save_coin_context
from context.snapshot import build_snapshot
from execution.financial_layer import FinancialLayer
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import render_position_status_html


@registry.register("check_position")
async def on_check_position(action):
    from agents.position_agent import PositionAgent

    action_value = action.payload.get("value", "")
    positions: dict = session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await bus.send_message("Position not found.")
        return

    profile: UserProfile = session.get("profile")
    asset: Asset = session.get("asset")
    if not profile or not asset:
        await bus.send_message("Session expired. Please refresh.")
        return

    position_agent: PositionAgent = session.get("position_agent")
    if not position_agent:
        await bus.send_message("Position agent not initialized.")
        return

    snapshot = await build_snapshot(
        asset=asset.symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
        mcp=mcp,
    )
    position = position_agent.evaluate(position, snapshot, profile)
    positions[action_value] = position
    await save_coin_context(asset.symbol)

    html = render_position_status_html(position)
    await send_widget(html, "POSITION_STATUS", asset.symbol)


@registry.register("move_stop_be")
async def on_move_stop_breakeven(action):
    action_value = action.payload.get("value", "")
    positions: dict = session.get("positions", {})
    position = positions.get(action_value)
    if not position:
        await bus.send_message("Position not found.")
        return

    financial_layer: FinancialLayer = session.get("financial_layer")
    if not financial_layer:
        await bus.send_message("Financial layer not initialized.")
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    await bus.send_step_output(
        "Modify Stop", f"Moving stop to breakeven (${position.entry_avg:,.2f})..."
    )
    result = await financial_layer.modify_stop(action_value, position.entry_avg)

    await bus.send_message(
        f"Stop-loss moved to breakeven: **${position.entry_avg:,.2f}**\n"
        f"Status: {result.get('status', 'unknown')}"
    )
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=position.asset,
    )


@registry.register("partial_close")
async def on_partial_close(action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = session.get("financial_layer")
    if not financial_layer:
        await bus.send_message("Financial layer not initialized.")
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    await bus.send_step_output("Partial Close", "Closing 50% of position...")
    result = await financial_layer.partial_close(action_value, 50.0)

    await bus.send_message(
        f"Partial close executed: **50%** of position\nStatus: {result.get('status', 'unknown')}"
    )
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
    )


@registry.register("cancel_position")
async def on_cancel_position(action):
    action_value = action.payload.get("value", "")
    financial_layer: FinancialLayer = session.get("financial_layer")
    if not financial_layer:
        await bus.send_message("Financial layer not initialized.")
        return
    request_id = uuid.uuid4().hex[:10]
    await send_request_state(
        "Preparing execution logic",
        progress=25,
        request_kind="execution",
        request_id=request_id,
    )
    await bus.send_step_output("Cancel Orders", "Cancelling all orders...")
    result = await financial_layer.cancel_orders(action_value)

    positions: dict = session.get("positions", {})
    if action_value in positions:
        del positions[action_value]
        session.set("positions", positions)
    current_asset: Asset | None = session.get("asset")
    await save_coin_context((current_asset.symbol if current_asset else None) or action_value)

    await bus.send_message(f"All orders cancelled.\nStatus: {result.get('status', 'unknown')}")
    await send_request_state(
        "Execution update ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
    )
