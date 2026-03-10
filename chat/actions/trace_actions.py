"""Trace and risk warning action callbacks."""

from __future__ import annotations

from chat.action_registry import registry
from chat.handlers import send_widget
from chat.message_bus import bus
from runtime.session.adapter import session
from chat.widget_contracts import validate_widget_payload
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.trade_plan import TradePlan
from widgets.html import (
    render_decision_trace_html,
    render_risk_warning_html,
)


@registry.register("show_trace")
async def on_show_trace(action):
    """Show decision trace for a plan."""
    asset: Asset = session.get("asset")
    plan_id = action.payload.get("value", "")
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

    if not asset or not plan:
        await bus.send_message("No active plan to trace.")
        return

    mock = MockScenarios(asset=asset.symbol)
    trace = mock.decision_trace(plan)
    trace = validate_widget_payload("DECISION_TRACE", trace)
    html = render_decision_trace_html(trace)
    await send_widget(html, "DECISION_TRACE", asset.symbol)


@registry.register("show_risk_warning")
async def on_show_risk_warning(action):
    """Show risk warning for a position."""
    asset: Asset = session.get("asset")
    if not asset:
        await bus.send_message("No active asset. Please select a token.")
        return
    mock = MockScenarios(asset=asset.symbol)
    warning = mock.risk_warning()
    warning.position_id = action.payload.get("value", "")
    warning = validate_widget_payload("RISK_WARNING", warning)
    html = render_risk_warning_html(warning)
    await send_widget(html, "RISK_WARNING", asset.symbol)


@registry.register("dismiss")
async def on_dismiss(action):
    pass
