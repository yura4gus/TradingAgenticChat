"""Analysis handlers — analyze, snapshot, quick research, compare.

Phase 8: Wrapped with ``handler_span`` for structured observability.
"""

from __future__ import annotations

from runtime.requests.context import handler_span
from models.asset import Asset
from models.user_profile import UserProfile
from workflows.analysis_workflow import run_analyze, run_quick_research
from workflows.compare_workflow import run_compare


async def handle_analyze(asset: Asset, profile: UserProfile, params: dict | None = None):
    """Pull one-shot context snapshot and display as widget."""
    async with handler_span("analyze", asset, params, fallback_kind="analyze") as ctx:
        await run_analyze(asset, profile, ctx.request_id, ctx.request_kind)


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
        symbol = asset.symbol if isinstance(asset, Asset) else (asset or "ETH")
        await run_compare(symbol, ctx.request_id, ctx.request_kind)
