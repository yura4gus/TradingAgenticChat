"""Setup actions — confirm/cancel plans, generate/apply setups."""

from __future__ import annotations

import uuid

from chat.action_registry import registry
from chat.actions.helpers import _action_request_meta
from chat.billing import run_billed
from chat.handlers import (
    WidgetBatch,
    handle_trade_plan,
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.session.adapter import session
from runtime.session.state import KNOWN_ASSETS, credit_manager, template_registry
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.trade_plan import TradePlan
from models.user_profile import UserProfile
from execution.financial_layer import FinancialLayer
from widgets.html import (
    render_position_status_html,
    render_trade_receipt_html,
)

logger = get_logger(__name__)


@registry.register("confirm_execute")
async def on_confirm_execute(action):
    """V7.0: Confirm -> Execute -> Trade Receipt -> Position Management."""
    profile: UserProfile = session.get("profile")
    if not profile:
        await bus.send_message("Session expired. Please refresh.")
        return

    if credit_manager.requires_deposit(profile, "confirm_execute"):
        await bus.send_message(credit_manager.render_deposit_prompt())
        return

    plan_id = action.payload.get("value", "")
    request_id = uuid.uuid4().hex[:10]
    setups: dict = session.get("trade_setups", {})
    setup = setups.get(plan_id, {})
    plan = None

    if setup.get("planData"):
        try:
            plan = TradePlan.model_validate(setup["planData"])
        except Exception:
            plan = None

    if not plan:
        pending = session.get("pending_plan")
        if pending and pending.plan_id == plan_id:
            plan = pending

    if not plan:
        await bus.send_message("Plan not found or expired.")
        return

    await send_request_state(
        "Preparing execution logic",
        progress=12,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )

    from chat.setup_manager import setup_manager

    if plan_id in setups:
        await setup_manager.confirm_setup(plan_id)

    financial_layer: FinancialLayer = session.get("financial_layer")
    if not financial_layer:
        await bus.send_message("Financial layer not initialized.")
        return

    logger.info(
        "Executing trade plan",
        extra={"event": "action_callback", "action": "confirm_execute", "asset": plan.asset},
    )

    try:
        await send_request_state(
            "Submitting orders",
            progress=55,
            request_kind="execution",
            request_id=request_id,
            asset_symbol=plan.asset,
        )
        await bus.send_step_output("Execution", "Sending orders to financial layer...")
        position = await financial_layer.execute_plan(plan)
    except Exception as exc:
        await setup_manager.mark_failed(plan_id)
        err_name = type(exc).__name__
        await bus.send_message(f"Execution failed for setup `{plan_id}`: {err_name}")
        await send_request_state(
            "Execution failed",
            status="done",
            progress=100,
            request_kind="execution",
            request_id=request_id,
            asset_symbol=plan.asset,
        )
        return

    logger.info(
        "Plan executed",
        extra={
            "event": "plan_executed",
            "position_id": position.position_id,
            "asset": plan.asset,
        },
    )

    positions: dict = session.get("positions", {})
    positions[position.position_id] = position
    session.set("positions", positions)
    await setup_manager.mark_executed(plan.plan_id, position.position_id)

    # Show receipt + position status in a single assistant message
    await send_request_state(
        "Building execution widgets",
        progress=82,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )
    mock = MockScenarios(asset=plan.asset)
    receipt = mock.trade_receipt(plan)
    receipt.position_id = position.position_id
    receipt = validate_widget_payload("TRADE_RECEIPT", receipt)
    position = validate_widget_payload("POSITION_STATUS", position)
    receipt_html = render_trade_receipt_html(receipt)
    pos_html = render_position_status_html(position)

    actions = [
        {
            "name": "check_position",
            "label": "Refresh Status",
            "payload": {"value": position.position_id},
        },
        {
            "name": "move_stop_be",
            "label": "Stop -> Breakeven",
            "payload": {"value": position.position_id},
        },
        {
            "name": "partial_close",
            "label": "Close 50%",
            "payload": {"value": position.position_id},
        },
        {
            "name": "show_risk_warning",
            "label": "Risk Check",
            "payload": {"value": position.position_id},
        },
        {
            "name": "cancel_position",
            "label": "Cancel All",
            "payload": {"value": position.position_id},
        },
    ]

    batch = WidgetBatch()
    batch.add_widget(receipt_html, "TRADE_RECEIPT", plan.asset)
    batch.add_widget(pos_html, "POSITION_STATUS", plan.asset)
    batch.add_note("**Position is live.** Use the buttons below to manage it.")
    await batch.send(actions=actions)
    await send_request_state(
        "Execution ready",
        status="done",
        progress=100,
        request_kind="execution",
        request_id=request_id,
        asset_symbol=plan.asset,
    )


@registry.register("cancel_plan")
async def on_cancel_plan(action):
    plan_id = action.payload.get("value", "")
    from chat.setup_manager import setup_manager

    request_id = uuid.uuid4().hex[:10]
    setups = session.get("trade_setups", {}) or {}
    asset_symbol = setups.get(plan_id, {}).get("asset") or ""

    # Check if executed — give user guidance to use close instead
    if plan_id in setups and setups[plan_id].get("status") == "executed":
        await bus.send_message(
            "Setup already executed. Use **Close Setup** to stop tracking this idea."
        )
        await send_request_state(
            "Setup update blocked",
            status="done",
            progress=100,
            request_kind="modify_setup",
            request_id=request_id,
            asset_symbol=asset_symbol,
        )
        return

    await send_request_state(
        "Updating setup state",
        progress=50,
        request_kind="modify_setup",
        request_id=request_id,
    )

    cancelled = await setup_manager.cancel_setup(plan_id, source="action")
    if cancelled:
        await bus.send_message("Trade plan cancelled.")
    else:
        await bus.send_message("Setup already cancelled or not found.")

    await send_request_state(
        "Setup cancelled",
        status="done",
        progress=100,
        request_kind="modify_setup",
        request_id=request_id,
        asset_symbol=asset_symbol,
    )


@registry.register("close_setup")
async def on_close_setup(action):
    """Close setup tracking without closing any live position."""
    plan_id = action.payload.get("value", "")
    from chat.setup_manager import setup_manager

    request_id = uuid.uuid4().hex[:10]
    setups = session.get("trade_setups", {}) or {}
    asset_symbol = setups.get(plan_id, {}).get("asset") or ""

    if plan_id not in setups:
        await bus.send_message("Setup not found.")
        return

    await send_request_state(
        "Updating setup state",
        progress=50,
        request_kind="modify_setup",
        request_id=request_id,
    )

    closed = await setup_manager.close_setup(plan_id)
    if closed:
        await bus.send_message(
            f"Setup `{plan_id}` marked as closed. "
            "This closes setup tracking only and does not close any live position."
        )
    else:
        await bus.send_message("Setup already closed or cancelled.")

    await send_request_state(
        "Setup updated",
        status="done",
        progress=100,
        request_kind="modify_setup",
        request_id=request_id,
        asset_symbol=asset_symbol,
    )


@registry.register("generate_setup")
async def on_generate_setup(action):
    """V7.0: Generate setup from dashboard data."""
    profile: UserProfile = session.get("profile")
    asset: Asset = session.get("asset")
    if not profile or not asset:
        return
    request_id = uuid.uuid4().hex[:10]
    params = {"__request_id": request_id, "__request_kind": "trade_setup"}
    await run_billed(
        profile,
        "trade_plan",
        source="action_generate_setup",
        command="generate_setup",
        request_id=request_id,
        idempotency_key=f"generate_setup:{request_id}:{asset.symbol}",
        operation=lambda: handle_trade_plan(asset, profile, params),
    )


@registry.register("apply_setup")
async def on_apply_setup(action):
    """Apply a setup from the global feed to generate a trade plan."""
    profile: UserProfile = session.get("profile")
    asset_symbol = action.payload.get("value", "")
    asset = KNOWN_ASSETS.get(asset_symbol)
    if asset and profile:
        _request_id, params = _action_request_meta("trade_setup", asset.symbol)
        await handle_trade_plan(asset, profile, params)
