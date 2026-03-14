"""Rebalance workflow — portfolio analysis + rebalance suggestions.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.llm_summary import generate_summary_if_available
from activities.process_flow import process_flow
from chat.handlers.state_emitters import (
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
        async with process_flow(request_id, request_kind, asset.symbol) as flow:
            # Step 1: Fetch portfolio analysis
            await flow.step("portfolio")
            try:
                card = await mcp.get_portfolio_analysis(profile.user_id)
            except Exception:
                await bus.send_message("Failed to fetch portfolio data.")
                return RebalanceResult(success=False)
            await flow.complete("portfolio")

            # Step 2: Render portfolio widget
            await flow.step("rebalance")
            html = render_portfolio_analysis_html(card)
            await send_widget(html, "PORTFOLIO_ANALYSIS", asset.symbol)
            await flow.complete("rebalance", widget_type="PORTFOLIO_ANALYSIS")

            # Step 3: Generate summary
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

            from chat.outcome_builder import build_rebalance_outcome
            await flow.finish("Rebalance complete", outcome=build_rebalance_outcome(asset.symbol, card))
            return RebalanceResult(success=True, has_suggestions=has_suggestions)
