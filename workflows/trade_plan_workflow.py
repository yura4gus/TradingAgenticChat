"""Trade plan workflow — snapshot → agent analysis → setup card + confirm.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.session_updates import ensure_snapshot
from activities.trade_setup import build_confirm_data, store_trade_setup
from agents.base import BaseAgent
from chat.handlers.state_emitters import (
    send_request_state,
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
) -> TradePlanResult:
    """Execute the trade plan workflow.

    Steps:
    1. Ensure snapshot exists (build if needed)
    2. Run trade agent to generate plan
    3. Store setup in session
    4. Build and send setup + confirm widgets
    5. Present action buttons

    Returns TradePlanResult.
    """
    async with workflow_span("trade_plan", asset.symbol, request_id, request_kind):
        # Step 1: Ensure snapshot
        snapshot, was_built = await ensure_snapshot(asset.symbol, profile, mcp)
        if was_built:
            await send_request_state(
                "Building context snapshot",
                progress=25,
                request_kind=request_kind,
                request_id=request_id,
            )
            await bus.send_step_output("Context Snapshot", f"Pulling snapshot for {asset.symbol}...")

        # Step 2: Run trade agent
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
        await send_request_state(
            "Preparing setup widgets",
            progress=85,
            request_kind=request_kind,
            request_id=request_id,
        )

        setup_html = render_setup_card_html(plan, profile)
        confirm_data = build_confirm_data(plan, profile)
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

        # Step 5: Present actions
        await bus.ask_action(
            "**Ready for execution.** Review the setup above, then confirm or cancel.",
            actions,
        )

        await send_setup_state(asset.symbol)

        return TradePlanResult(success=True, plan=plan, plan_id=plan.plan_id)
