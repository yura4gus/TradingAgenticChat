"""Dashboard workflow — progressive widget streaming with pipeline metrics.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from activities.llm_summary import generate_summary_if_available
from activities.widget_assembly import (
    assemble_pipeline_widgets,
    finalize_pipeline_run,
    handle_pipeline_error,
)
from agents.base import BaseAgent
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    send_request_state,
    send_widget,
)
from runtime.requests.context import workflow_span
from runtime.session.adapter import session
from runtime.session.state import mcp
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_flow_pressure_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_quick_stats_html,
    render_whale_tracker_html,
)

DASHBOARD_RENDERERS = {
    "QUICK_STATS": render_quick_stats_html,
    "MARKET_MOOD": render_market_mood_html,
    "FLOW_PRESSURE": render_flow_pressure_html,
    "LEVELS": render_levels_html,
    "INDICATORS": render_indicators_html,
    "WHALE_TRACKER": render_whale_tracker_html,
}

DASHBOARD_ORDER = [
    "QUICK_STATS",
    "MARKET_MOOD",
    "FLOW_PRESSURE",
    "LEVELS",
    "INDICATORS",
    "WHALE_TRACKER",
]


@dataclass
class DashboardResult:
    """Output of the dashboard workflow."""

    success: bool
    summary_text: str


async def run_dashboard(
    asset: Asset,
    profile: UserProfile,
    request_id: str,
    request_kind: str,
) -> DashboardResult:
    """Execute the full dashboard workflow.

    Steps:
    1. Run pipeline to fetch all widget data
    2. Assemble widgets progressively with progress emission
    3. Finalize pipeline metrics and save context
    4. Generate LLM summary

    Returns DashboardResult with summary text for the service to present.
    """
    symbol = asset.symbol
    async with workflow_span("dashboard", symbol, request_id, request_kind) as ctx:
        styles_sent = False

        async def _send_dashboard_widget(html: str, widget_type: str) -> None:
            nonlocal styles_sent
            await send_widget(html, widget_type, symbol)
            styles_sent = True

        await send_request_state(
            "Preparing market snapshot",
            progress=16,
            request_kind=request_kind,
            request_id=request_id,
        )

        try:
            run = await chat_pipeline.run_dashboard(mcp=mcp, asset_symbol=symbol)
        except Exception as exc:
            await handle_pipeline_error("dashboard", symbol, exc)
            return DashboardResult(success=False, summary_text="")

        plan = chat_pipeline.planner.build("dashboard")
        stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}

        # Override renderers to inject include_styles on first widget
        def _make_styled_renderer(renderer, wt):
            def _render(payload, **kwargs):
                nonlocal styles_sent
                result = renderer(payload, include_styles=not styles_sent)
                styles_sent = True
                return result

            return _render

        styled_renderers = {
            wt: _make_styled_renderer(r, wt) for wt, r in DASHBOARD_RENDERERS.items()
        }

        assembly_ms = await assemble_pipeline_widgets(
            run,
            styled_renderers,
            DASHBOARD_ORDER,
            stage_by_widget,
            request_id=request_id,
            request_kind=request_kind,
            asset_symbol=symbol,
            base_progress=16,
            progress_range=76,
            send_widget_fn=lambda html, wt: send_widget(html, wt, symbol),
        )

        await finalize_pipeline_run(
            run,
            "dashboard",
            symbol,
            assembly_ms,
            log_source_label="Dashboard",
        )

        # Generate LLM dashboard summary
        summary_text = ""
        if mcp.has_llm_research:
            summary_context = {
                wt: getattr(p, "model_dump", lambda: {})(mode="json")
                if hasattr(p, "model_dump")
                else {}
                for wt, p in run.widget_payloads.items()
            }
            summary_text = await generate_summary_if_available(
                mcp, "DASHBOARD", symbol, summary_context
            ) or ""

        if not summary_text:
            agent: BaseAgent = session.get("trade_agent")
            persona = agent.persona_name if agent else "Agent"
            summary_text = f"Dashboard loaded. **{persona}** is ready to generate a setup."

        return DashboardResult(success=True, summary_text=summary_text)
