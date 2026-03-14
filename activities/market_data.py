"""Market data fetching activities — LLM + mock fallback."""

from __future__ import annotations

from typing import Any

from activities.llm_summary import fetch_with_llm_fallback
from mock.scenarios import MockScenarios


async def fetch_market_mood(mcp: Any, symbol: str):
    """Fetch market mood / sentiment data with LLM fallback to mock."""
    return await mcp.get_market_mood(symbol)


async def fetch_indicators(mcp: Any, symbol: str):
    """Fetch technical indicators data with LLM fallback to mock."""
    return await mcp.get_indicators(symbol)


async def fetch_levels(mcp: Any, symbol: str):
    """Fetch key levels data with LLM fallback to mock."""
    return await mcp.get_levels(symbol)


async def fetch_flow_pressure(mcp: Any, symbol: str):
    """Fetch flow pressure data with LLM fallback to mock."""
    return await mcp.get_flow_pressure(symbol)


async def fetch_quick_stats(mcp: Any, symbol: str):
    """Fetch quick stats data with LLM fallback to mock."""
    return await mcp.get_quick_stats(symbol)


async def fetch_narrative_pulse(mcp: Any):
    """Fetch narrative pulse data."""
    return await mcp.get_narrative_pulse()


async def fetch_btc_analysis(mcp: Any, symbol: str):
    """Fetch comprehensive asset analysis data."""
    return await mcp.get_btc_analysis(symbol)
