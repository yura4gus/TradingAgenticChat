"""Portfolio and risk budget provider.

In production: calls financial layer API for current portfolio state,
exposure, available risk budget.
Stub implementation returns realistic demo data.
"""

from __future__ import annotations

from typing import Any


async def fetch_portfolio(user_id: str) -> dict[str, Any]:
    """Fetch portfolio state and risk budget for a user.

    TODO: Replace with real financial layer API call.
    """
    return {
        "total_value_usd": 10_000.00,
        "available_balance_usd": 6_500.00,
        "open_positions": 2,
        "total_exposure_pct": 35.0,
        "unrealized_pnl_usd": 120.50,
        "available_risk_pct": 8.5,
        "daily_pnl_usd": 45.20,
        "max_drawdown_reached_pct": 2.1,
    }
