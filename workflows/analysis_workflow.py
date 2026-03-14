"""Analysis workflows — snapshot building and quick research pipeline.

Phase 7+8: Wrapped with ``workflow_span`` for structured observability.
"""

from __future__ import annotations

from dataclasses import dataclass

from activities.llm_summary import generate_and_send_summary
from activities.process_flow import process_flow
from activities.session_updates import store_snapshot
from activities.widget_assembly import (
    assemble_pipeline_widgets,
    finalize_pipeline_run,
    handle_pipeline_error,
)
from chat.handlers.hydration import chat_pipeline
from chat.handlers.state_emitters import (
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
        async with process_flow(request_id, request_kind, asset.symbol) as flow:
            await flow.step("snapshot")
            snapshot = await build_snapshot(
                asset=asset.symbol,
                user_id=profile.user_id,
                timeframes=profile.analysis_config.default_timeframes,
                mcp=mcp,
            )
            await store_snapshot(snapshot, asset.symbol)
            await flow.complete("snapshot")

            await flow.step("analyzing")
            html = render_snapshot_html(snapshot)
            await send_widget(html, "SNAPSHOT", asset.symbol)
            await flow.complete("analyzing", widget_type="SNAPSHOT")

            await generate_and_send_summary(mcp, "SNAPSHOT", asset.symbol, {
                "asset": asset.symbol,
                "risk_flags": snapshot.risk_flags,
            })

            await flow.finish("Analysis complete", outcome=f"{asset.symbol} snapshot ready.")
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
        async with process_flow(request_id, request_kind, token) as flow:
            await flow.step("snapshot")

            try:
                run = await chat_pipeline.run_quick_research(mcp=mcp, asset_symbol=token)
            except Exception as exc:
                await handle_pipeline_error("quick_research", token, exc)
                return False

            await flow.complete("snapshot")

            # Step-by-step widget assembly
            import time as _time

            t_asm = _time.perf_counter()
            widget_step_map = {
                "MARKET_MOOD": "market_mood",
                "NARRATIVE_PULSE": "narrative_pulse",
            }

            for widget_type in QUICK_RESEARCH_ORDER:
                payload = run.widget_payloads.get(widget_type)
                if payload is None:
                    continue
                from chat.widget_contracts import validate_widget_payload

                payload = validate_widget_payload(widget_type, payload)
                step_id = widget_step_map.get(widget_type, widget_type.lower())
                await flow.step(step_id)
                renderer = QUICK_RESEARCH_RENDERERS[widget_type]
                await send_widget(renderer(payload), widget_type, token)
                await flow.complete(step_id, widget_type=widget_type)

            assembly_ms = int((_time.perf_counter() - t_asm) * 1000)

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

            widgets_built = len([wt for wt in QUICK_RESEARCH_ORDER if run.widget_payloads.get(wt)])

            # #8: Deterministic outcome from analysis widgets
            from chat.outcome_builder import build_analysis_outcome
            outcome = build_analysis_outcome(token, run.widget_payloads)

            await flow.finish(f"{widgets_built} widgets built", outcome=outcome)
            return True
