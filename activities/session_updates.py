"""Session update activities — snapshot storage, context saving."""

from __future__ import annotations

from runtime.session.adapter import session
from runtime.session.state import save_coin_context


async def store_snapshot(snapshot, asset_symbol: str) -> None:
    """Store snapshot in session and save coin context."""
    session.set("last_snapshot", snapshot)
    await save_coin_context(asset_symbol)


async def ensure_snapshot(asset_symbol: str, profile, mcp):
    """Return existing snapshot if valid, otherwise build a new one."""
    from context.snapshot import build_snapshot

    snapshot = session.get("last_snapshot")
    if snapshot and snapshot.asset == asset_symbol:
        return snapshot, False

    snapshot = await build_snapshot(
        asset=asset_symbol,
        user_id=profile.user_id,
        timeframes=profile.analysis_config.default_timeframes,
        mcp=mcp,
    )
    await store_snapshot(snapshot, asset_symbol)
    return snapshot, True
