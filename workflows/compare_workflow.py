"""Compare workflow — side-by-side asset comparison with LLM fallback.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.llm_summary import fetch_with_llm_fallback, generate_and_send_summary
from activities.process_flow import process_flow
from chat.handlers.state_emitters import (
    send_widget,
)
from runtime.requests.context import workflow_span
from runtime.session.state import mcp
from mock.scenarios import MockScenarios
from widgets.html import render_compare_html


@dataclass
class CompareResult:
    """Output of the compare workflow."""

    success: bool
    conclusion: str = ""


async def run_compare(
    symbol: str,
    request_id: str,
    request_kind: str,
) -> CompareResult:
    """Execute the compare workflow.

    Steps:
    1. Fetch comparison data via LLM or mock fallback
    2. Render compare widget
    3. Generate LLM summary

    Returns CompareResult.
    """
    async with workflow_span("compare", symbol, request_id, request_kind):
        async with process_flow(request_id, request_kind, symbol) as flow:
            # Step 1: Fetch comparison data
            await flow.step("snapshot")

            data = None
            if mcp.has_llm_research:
                from widgets.html.compare import CompareAsset, CompareData

                def _raw_to_compare(raw):
                    return CompareData(
                        asset_a=CompareAsset(**raw["asset_a"]),
                        asset_b=CompareAsset(**raw["asset_b"]),
                        conclusion=raw.get("conclusion", ""),
                        better_for_style=raw.get("better_for_style", {}),
                    )

                data = await fetch_with_llm_fallback(
                    mcp,
                    "COMPARE",
                    symbol,
                    "COMPARE",
                    f"Compare {symbol} with its natural peer. Use realistic market data.",
                    None,
                    lambda: MockScenarios(asset=symbol).compare_data(),
                    raw_to_model=_raw_to_compare,
                )
            else:
                data = MockScenarios(asset=symbol).compare_data()

            await flow.complete("snapshot")

            # Step 2: Render compare widget
            await flow.step("analyzing")
            html = render_compare_html(data)
            await send_widget(html, "COMPARE", symbol)
            await flow.complete("analyzing", widget_type="COMPARE")

            # Step 3: Generate LLM summary
            await generate_and_send_summary(mcp, "COMPARE", symbol, {"conclusion": data.conclusion})

            outcome = data.conclusion[:200] if data.conclusion else f"{symbol} comparison complete."
            await flow.finish("Comparison complete", outcome=outcome)
            return CompareResult(success=True, conclusion=data.conclusion)
