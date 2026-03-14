"""Trade plan workflow — snapshot → agent analysis → setup card + confirm.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from activities.llm_summary import generate_and_send_summary
from activities.process_flow import process_flow
from activities.session_updates import ensure_snapshot
from activities.trade_setup import build_confirm_data, store_trade_setup
from agents.base import BaseAgent
from chat.handlers.state_emitters import (
    send_setup_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import workflow_span
from runtime.session.adapter import session
from runtime.session.state import mcp
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_confirm_html,
    render_setup_card_html,
)

if TYPE_CHECKING:
    from activities.process_flow import FlowEmitter


@dataclass
class TradePlanResult:
    """Output of the trade plan workflow."""

    success: bool
    plan: object = None
    plan_id: str = ""


async def run_trade_plan(
    asset: Asset,
    profile: UserProfile,
    request_id: str,
    request_kind: str,
    *,
    parent_flow: FlowEmitter | None = None,
) -> TradePlanResult:
    """Execute the trade plan workflow.

    Steps:
    1. Ensure snapshot exists (build if needed)
    2. Run trade agent to generate plan
    3. Store setup in session
    4. Build and send setup + confirm widgets
    5. Present action buttons

    Args:
        parent_flow: Optional existing FlowEmitter to continue (avoids duplicate flow).

    Returns TradePlanResult.
    """
    async with workflow_span("trade_plan", asset.symbol, request_id, request_kind):
        if parent_flow:
            return await _run_trade_plan_body(parent_flow, asset, profile)
        async with process_flow(request_id, request_kind, asset.symbol) as flow:
            return await _run_trade_plan_body(flow, asset, profile)


async def _run_trade_plan_body(
    flow: FlowEmitter,
    asset: Asset,
    profile: UserProfile,
) -> TradePlanResult:
    """Inner trade plan logic — shared between standalone and parent-flow modes."""
    # Step 1: Ensure snapshot
    await flow.step("snapshot")
    snapshot, was_built = await ensure_snapshot(asset.symbol, profile, mcp)
    await flow.complete("snapshot")

    # Step 2: Run trade agent
    trade_agent: BaseAgent = session.get("trade_agent")

    try:
        await flow.step("trade_plan", agent_name=trade_agent.persona_name)
        plan = await trade_agent.generate_plan(snapshot, profile)
        await flow.complete("trade_plan")
    except RuntimeError as exc:
        await bus.send_message(f"**Agent error:** {exc}")
        return TradePlanResult(success=False)
    except Exception as exc:
        await bus.send_message(
            f"**Agent error:** Failed to generate trade plan — {type(exc).__name__}: {exc}"
        )
        return TradePlanResult(success=False)

    # Step 3: Store setup
    session.set("pending_plan", plan)
    await store_trade_setup(plan, asset.symbol)

    # Step 4: Build and send widgets
    await flow.step("setup")
    setup_html = render_setup_card_html(plan, profile)
    await send_widget(setup_html, "SETUP", asset.symbol)
    await flow.complete("setup", widget_type="SETUP")

    await flow.step("confirm")
    confirm_data = build_confirm_data(plan, profile)
    confirm_html = render_confirm_html(confirm_data)
    await send_widget(confirm_html, "CONFIRM", asset.symbol)
    await flow.complete("confirm", widget_type="CONFIRM")

    # Step 5: Present actions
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

    await bus.ask_action(
        "**Ready for execution.** Review the setup above, then confirm or cancel.",
        actions,
    )
    await send_setup_state(asset.symbol)

    await generate_and_send_summary(mcp, "SETUP", asset.symbol, {
        "side": plan.side,
        "entry": str(plan.avg_entry_price()),
        "stop_loss": str(plan.stop_loss),
        "take_profit": str(plan.take_profits[0].price) if plan.take_profits else "N/A",
        "plan_id": plan.plan_id,
    })

    # #8: Deterministic outcome from trade plan
    from chat.outcome_builder import build_trade_plan_outcome
    outcome = build_trade_plan_outcome(asset.symbol, plan)

    await flow.finish("Trade setup ready", outcome=outcome)

    return TradePlanResult(success=True, plan=plan, plan_id=plan.plan_id)
