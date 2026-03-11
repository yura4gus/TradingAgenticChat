"""Analysis workflows — snapshot building and quick research pipeline.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.llm_summary import generate_and_send_summary
from activities.session_updates import store_snapshot
from activities.widget_assembly import (
    assemble_pipeline_widgets,
    finalize_pipeline_run,
    handle_pipeline_error,
)
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
    send_request_state,
    send_widget,
)
from chat.message_bus import bus
from runtime.requests.context import workflow_span
from runtime.session.state import mcp
from context.snapshot import build_snapshot
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import (
    render_market_mood_html,
    render_narrative_pulse_html,
    render_snapshot_html,
)

QUICK_RESEARCH_RENDERERS = {
    "MARKET_MOOD": render_market_mood_html,
    "NARRATIVE_PULSE": render_narrative_pulse_html,
}

QUICK_RESEARCH_ORDER = ["MARKET_MOOD", "NARRATIVE_PULSE"]


@dataclass
class AnalyzeResult:
    """Output of the analyze workflow."""

    success: bool
    snapshot: object = None


async def run_analyze(
    asset: Asset,
    profile: UserProfile,
    request_id: str,
    request_kind: str,
) -> AnalyzeResult:
    """Build context snapshot, store, render and send widget."""
    async with workflow_span("analyze", asset.symbol, request_id, request_kind):
        await bus.send_step_output(
            "Context Snapshot", f"Pulling unified snapshot for {asset.symbol}..."
        )
        snapshot = await build_snapshot(
            asset=asset.symbol,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            mcp=mcp,
        )
        await store_snapshot(snapshot, asset.symbol)

        html = render_snapshot_html(snapshot)
        await send_request_state(
            "Preparing widgets",
            progress=80,
            request_kind=request_kind,
            request_id=request_id,
        )
        await send_widget(html, "SNAPSHOT", asset.symbol)
        return AnalyzeResult(success=True, snapshot=snapshot)


async def run_quick_research(
    token: str,
    request_id: str,
    request_kind: str,
) -> bool:
    """Run quick research pipeline — mood + narrative pulse.

    Returns True on success, False on failure.
    """
    async with workflow_span("quick_research", token, request_id, request_kind):
        plan = chat_pipeline.planner.build("quick_research")
        stage_by_widget = {job.widget_type: job.stage_label for job in plan.widget_jobs}

        try:
            run = await chat_pipeline.run_quick_research(mcp=mcp, asset_symbol=token)
        except Exception as exc:
            await handle_pipeline_error("quick_research", token, exc)
            return False

        assembly_ms = await assemble_pipeline_widgets(
            run,
            QUICK_RESEARCH_RENDERERS,
            QUICK_RESEARCH_ORDER,
            stage_by_widget,
            request_id=request_id,
            request_kind=request_kind,
            asset_symbol=token,
            base_progress=30,
            progress_range=60,
        )

        await finalize_pipeline_run(
            run,
            "quick_research",
            token,
            assembly_ms,
            log_source_label="Quick research",
        )

        # Generate LLM summary if available
        if mcp.has_llm_research:
            summary_context = {
                wt: getattr(p, "model_dump", lambda: {})(mode="json")
                if hasattr(p, "model_dump")
                else {}
                for wt, p in run.widget_payloads.items()
            }
            await generate_and_send_summary(mcp, "QUICK_RESEARCH", token, summary_context)

        return True
