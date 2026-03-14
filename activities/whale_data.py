"""Whale data fetching activities — LLM + mock fallback."""

from __future__ import annotations

from typing import Any

from activities.llm_summary import fetch_with_llm_fallback
from mock.scenarios import MockScenarios


async def fetch_whale_tracker(mcp: Any, symbol: str):
    """Fetch whale tracker data with LLM fallback to mock."""
    return await mcp.get_whale_tracker(symbol)


async def fetch_token_onchain(mcp: Any, symbol: str):
    """Fetch token on-chain analysis data with LLM fallback to mock."""
    return await mcp.get_token_onchain(symbol)
