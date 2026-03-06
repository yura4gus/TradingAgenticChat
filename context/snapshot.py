"""One-shot context snapshot builder.

Pulls a unified snapshot from all MCP data sources before the agent
builds a decision. The agent works from the snapshot, not from user text.

In production each provider calls a real API. Here we define the snapshot
model and a builder that aggregates from provider interfaces.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from context.providers.execution import fetch_execution_state
from context.providers.news import fetch_news
from context.providers.onchain import fetch_onchain
from context.providers.portfolio import fetch_portfolio
from context.providers.technical import fetch_technical


class ContextSnapshot(BaseModel):
    """Unified context snapshot — the single source of truth for the agent."""

    snapshot_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Data sections
    technical: dict[str, Any] = Field(default_factory=dict)
    onchain: dict[str, Any] = Field(default_factory=dict)
    news: list[dict[str, Any]] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    portfolio: dict[str, Any] = Field(default_factory=dict)
    execution_state: dict[str, Any] = Field(default_factory=dict)


async def build_snapshot(
    asset: str,
    user_id: str,
    timeframes: list[str] | None = None,
    mcp: Any | None = None,
) -> ContextSnapshot:
    """Build a complete context snapshot for the given asset.

    Calls all data providers and assembles the result.  When an
    ``MCPOrchestrator`` is provided, providers try the real MCP service
    first and fall back to demo data.
    """

    technical = await fetch_technical(asset, timeframes or ["1h", "4h", "1d"], mcp=mcp)
    onchain = await fetch_onchain(asset, mcp=mcp)
    news = await fetch_news(asset, mcp=mcp)
    portfolio = await fetch_portfolio(user_id, mcp=mcp)
    execution = await fetch_execution_state(user_id, asset, mcp=mcp)

    # Derive risk flags from the collected data
    risk_flags = _derive_risk_flags(technical, onchain, portfolio)

    return ContextSnapshot(
        asset=asset,
        technical=technical,
        onchain=onchain,
        news=news,
        risk_flags=risk_flags,
        portfolio=portfolio,
        execution_state=execution,
    )


def _derive_risk_flags(
    technical: dict[str, Any],
    onchain: dict[str, Any],
    portfolio: dict[str, Any],
) -> list[str]:
    """Derive risk flags from snapshot data."""
    flags: list[str] = []

    # Example rules (in production these come from a rules engine)
    rsi = technical.get("indicators", {}).get("RSI_14")
    if rsi is not None:
        if rsi > 80:
            flags.append("RSI overbought (>80) — reversal risk")
        elif rsi < 20:
            flags.append("RSI oversold (<20) — potential bounce")

    volume_change = technical.get("indicators", {}).get("volume_change_pct")
    if volume_change is not None and volume_change < -50:
        flags.append("Volume declining sharply — low conviction moves")

    available_risk = portfolio.get("available_risk_pct")
    if available_risk is not None and available_risk < 2:
        flags.append("Available risk budget nearly exhausted")

    whale_activity = onchain.get("whale_transactions_24h")
    if whale_activity is not None and whale_activity > 50:
        flags.append("High whale activity — potential large move")

    return flags
