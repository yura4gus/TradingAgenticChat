"""Portfolio and risk budget provider.

In production: calls financial layer MCP server for current portfolio state,
exposure, available risk budget.
Falls back to built-in demo data when MCP is unavailable.
"""

from __future__ import annotations

from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)


async def fetch_portfolio(
    user_id: str,
    mcp: Any | None = None,
) -> dict[str, Any]:
    """Fetch portfolio state and risk budget for a user.

    If an MCPOrchestrator is provided, tries the MCP trading server first.
    Falls back to built-in demo data.
    """
    if mcp is not None:
        try:
            from integrations.mcp_servers import MCPServerType

            result = await mcp._server(MCPServerType.TRADING).call(
                "get_portfolio",
                {"user_id": user_id},
            )
            if result and isinstance(result, dict) and "total_value_usd" in result:
                logger.debug("Portfolio data from MCP for %s", user_id)
                return result
        except Exception:
            logger.debug("MCP portfolio fetch failed for %s, using demo", user_id)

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
