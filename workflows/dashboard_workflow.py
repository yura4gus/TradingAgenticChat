"""Dashboard workflow — progressive widget streaming with pipeline metrics.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from activities.llm_summary import generate_summary_if_available
from activities.process_flow import process_flow
from activities.widget_assembly import (
    assemble_pipeline_widgets,
    finalize_pipeline_run,
    handle_pipeline_error,
)
from agents.base import BaseAgent
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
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
    2. Assemble widgets progressively with step-by-step emission
    3. Finalize pipeline metrics and save context
    4. Generate LLM summary

    Returns DashboardResult with summary text for the service to present.
    """
    symbol = asset.symbol
    async with workflow_span("dashboard", symbol, request_id, request_kind):
        async with process_flow(request_id, request_kind, symbol) as flow:
            styles_sent = False

            await flow.step("snapshot")  # → "Building Market Context"

            try:
                run = await chat_pipeline.run_dashboard(mcp=mcp, asset_symbol=symbol)
            except Exception as exc:
                await handle_pipeline_error("dashboard", symbol, exc)
                return DashboardResult(success=False, summary_text="")

            await flow.complete("snapshot")

            plan = chat_pipeline.planner.build("dashboard")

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

            # Step-by-step widget assembly with V2 process flow
            t_asm = __import__("time").perf_counter()
            widget_step_map = {
                "QUICK_STATS": "quick_stats",
                "MARKET_MOOD": "market_mood",
                "FLOW_PRESSURE": "flow_pressure",
                "LEVELS": "levels",
                "INDICATORS": "indicators",
                "WHALE_TRACKER": "whale_tracker",
            }

            for widget_type in DASHBOARD_ORDER:
                payload = run.widget_payloads.get(widget_type)
                if payload is None:
                    continue
                from chat.widget_contracts import validate_widget_payload

                payload = validate_widget_payload(widget_type, payload)
                step_id = widget_step_map.get(widget_type, widget_type.lower())
                await flow.step(step_id)
                renderer = styled_renderers[widget_type]
                await send_widget(renderer(payload), widget_type, symbol)
                await flow.complete(step_id, widget_type=widget_type)

            assembly_ms = int((__import__("time").perf_counter() - t_asm) * 1000)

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
                await flow.step("summary")
                summary_context = {
                    wt: getattr(p, "model_dump", lambda: {})(mode="json")
                    if hasattr(p, "model_dump")
                    else {}
                    for wt, p in run.widget_payloads.items()
                }
                summary_text = await generate_summary_if_available(
                    mcp, "DASHBOARD", symbol, summary_context
                ) or ""
                await flow.complete("summary")

            if not summary_text:
                agent: BaseAgent = session.get("trade_agent")
                persona = agent.persona_name if agent else "Agent"
                summary_text = f"Dashboard loaded. **{persona}** is ready to generate a setup."

            widgets_built = len([wt for wt in DASHBOARD_ORDER if run.widget_payloads.get(wt)])

            # #8: Deterministic bottom-line outcome from widget data
            from chat.outcome_builder import build_dashboard_outcome
            outcome = build_dashboard_outcome(symbol, run.widget_payloads)

            await flow.finish(f"{widgets_built} widgets built", outcome=outcome)

            return DashboardResult(success=True, summary_text=summary_text)
