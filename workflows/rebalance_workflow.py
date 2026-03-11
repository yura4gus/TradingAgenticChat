"""Rebalance workflow — portfolio analysis + rebalance suggestions.

Phase 8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.llm_summary import generate_summary_if_available
from chat.handlers.state_emitters import (
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import workflow_span
from runtime.session.state import mcp
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import render_portfolio_analysis_html


@dataclass
class RebalanceResult:
    """Output of the rebalance workflow."""

    success: bool
    has_suggestions: bool = False


async def run_rebalance(
    asset: Asset,
    profile: UserProfile,
    request_id: str,
    request_kind: str,
) -> RebalanceResult:
    """Execute the rebalance workflow.

    Steps:
    1. Fetch portfolio analysis via MCP
    2. Render portfolio widget
    3. Generate LLM summary if available
    4. Present rebalance suggestions

    Returns RebalanceResult.
    """
    async with workflow_span("rebalance", asset.symbol, request_id, request_kind):
        await send_request_state(
            "Analyzing portfolio",
            progress=25,
            request_kind=request_kind,
            request_id=request_id,
        )

        try:
            card = await mcp.get_portfolio_analysis(profile.user_id)
        except Exception:
            await bus.send_message("Failed to fetch portfolio data.")
            return RebalanceResult(success=False)

        await send_request_state(
            "Building portfolio widget",
            progress=60,
            request_kind=request_kind,
            request_id=request_id,
        )

        html = render_portfolio_analysis_html(card)
        await send_widget(html, "PORTFOLIO_ANALYSIS", asset.symbol)

        # Generate summary
        summary = await generate_summary_if_available(
            mcp, "PORTFOLIO_ANALYSIS", "PORTFOLIO", card.model_dump()
        )
        if summary:
            await bus.send_message(summary)

        has_suggestions = bool(card.rebalance_suggestions)
        if has_suggestions:
            await bus.send_message(
                "Rebalance suggestions are ready. "
                "Execution via OKX DEX — coming in next release."
            )

        return RebalanceResult(success=True, has_suggestions=has_suggestions)
