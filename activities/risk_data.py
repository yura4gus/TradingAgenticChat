"""Risk data fetching activities — LLM + mock fallback."""

from __future__ import annotations

from typing import Any

from activities.llm_summary import fetch_with_llm_fallback
from mock.scenarios import MockScenarios


async def fetch_risk_warning(mcp: Any, symbol: str):
    """Fetch risk warning data with LLM fallback to mock."""
    from widgets.html.risk_warning import RiskWarningData

    return await fetch_with_llm_fallback(
        mcp,
        "RISK_WARNING",
        symbol,
        "RISK_WARNING",
        f"Generate realistic risk warnings for {symbol} based on current market conditions.",
        RiskWarningData,
        lambda: MockScenarios(asset=symbol).risk_warning(),
    )
