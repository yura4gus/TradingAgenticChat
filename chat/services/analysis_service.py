"""Analysis handlers — analyze, snapshot, quick research, compare.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

from activities.llm_summary import fetch_with_llm_fallback, generate_and_send_summary
from chat.handlers.state_emitters import (
    _request_meta,
    send_request_state,
    send_widget,
)
from runtime.requests.context import handler_span
from runtime.session.state import mcp
from mock.scenarios import MockScenarios
from models.asset import Asset
from models.user_profile import UserProfile
from widgets.html import render_compare_html
from workflows.analysis_workflow import run_analyze, run_quick_research


async def handle_analyze(asset: Asset, profile: UserProfile, params: dict | None = None):
    """Pull one-shot context snapshot and display as widget."""
    async with handler_span("analyze", asset, params, fallback_kind="analyze") as ctx:
        request_id = ctx.request_id
        request_kind = ctx.request_kind
        await send_request_state(
            "Collecting context",
            progress=15,
            request_kind=request_kind,
            request_id=request_id,
        )
        await run_analyze(asset, profile, request_id, request_kind)
        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
        )


async def handle_asset_snapshot(asset: Asset, profile: UserProfile, params: dict):
    """Template: full asset snapshot."""
    async with handler_span("asset_snapshot", asset, params, fallback_kind="analyze") as ctx:
        await handle_analyze(
            asset,
            profile,
            {"__request_id": ctx.request_id, "__request_kind": ctx.request_kind},
        )


async def handle_quick_research(asset: Asset, profile: UserProfile, params: dict):
    """Template: quick research — mood + narrative pulse."""
    async with handler_span("quick_research", asset, params, fallback_kind="quick_research") as ctx:
        token = (params or {}).get("token", asset.symbol).upper()
        await run_quick_research(token, ctx.request_id, ctx.request_kind)


async def handle_compare(asset: Asset = None, profile: UserProfile = None, params: dict = None):
    """Show side-by-side asset comparison."""
    async with handler_span("compare", asset, params, fallback_kind="compare") as ctx:
        request_id = ctx.request_id
        request_kind = ctx.request_kind
        symbol = asset.symbol if isinstance(asset, Asset) else (asset or "ETH")
        await send_request_state(
            "Collecting context",
            progress=30,
            request_kind=request_kind,
            request_id=request_id,
        )

        data = None
        # Try LLM research
        if mcp.has_llm_research:
            await send_request_state(
                "AI comparing assets",
                progress=55,
                request_kind=request_kind,
                request_id=request_id,
            )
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

        html = render_compare_html(data)
        await send_widget(html, "COMPARE", symbol)

        await generate_and_send_summary(mcp, "COMPARE", symbol, {"conclusion": data.conclusion})

        await send_request_state(
            "Analysis ready",
            status="done",
            progress=100,
            request_kind=request_kind,
            request_id=request_id,
        )
