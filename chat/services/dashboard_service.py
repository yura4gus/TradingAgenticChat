"""Dashboard handler — thin wrapper around dashboard workflow."""

from __future__ import annotations

from chat.handlers.state_emitters import (
    _request_meta,
    send_flow_state,
    send_request_state,
)
from chat.message_bus import bus
from models.asset import Asset
from models.user_profile import UserProfile
from workflows.dashboard_workflow import run_dashboard


async def handle_dashboard(asset: Asset, profile: UserProfile, params: dict | None = None):
    """V7.0 core flow: progressively build and stream dashboard widgets."""
    request_id, request_kind = _request_meta(params, "dashboard")
    await send_flow_state("analysis_flow", asset_symbol=asset.symbol, context="building dashboard")
    await send_request_state(
        "Collecting context",
        progress=8,
        request_kind=request_kind,
        request_id=request_id,
    )

    result = await run_dashboard(asset, profile, request_id, request_kind)
    if not result.success:
        return

    await bus.ask_action(
        result.summary_text,
        [
            {
                "name": "generate_setup",
                "label": "Generate Setup (5cr)",
                "payload": {"value": asset.symbol},
                "tooltip": "Generate a trade setup based on dashboard data",
            }
        ],
    )
    await send_request_state(
        "Dashboard ready",
        status="done",
        progress=100,
        request_kind=request_kind,
        request_id=request_id,
    )
