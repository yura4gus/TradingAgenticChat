"""Technical analysis data provider.

In production: calls market data MCP server for TA levels, indicators, chart data.
Falls back to built-in demo data when MCP is unavailable.
"""

from __future__ import annotations

from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)

# Demo data keyed by asset symbol
_DEMO_DATA: dict[str, dict[str, Any]] = {
    "BTC": {
        "price": 68000.00,
        "support_levels": [66072.0, 61500.0, 52500.0],
        "resistance_levels": [70000.0, 75917.0, 80107.0],
        "indicators": {
            "RSI_14": 45.7,
            "MACD_signal": "bearish_cross",
            "EMA_20": 67500.0,
            "EMA_50": 69200.0,
            "volume_change_pct": -5.2,
            "ATR_14": 1800.0,
        },
        "trend": "sideways",
        "structure": "range_bound",
    },
    "ETH": {
        "price": 3250.00,
        "support_levels": [3100.0, 2950.0, 2800.0],
        "resistance_levels": [3400.0, 3600.0, 3800.0],
        "indicators": {
            "RSI_14": 58.3,
            "MACD_signal": "bullish_cross",
            "EMA_20": 3180.0,
            "EMA_50": 3050.0,
            "volume_change_pct": 12.5,
            "ATR_14": 85.0,
        },
        "trend": "uptrend",
        "structure": "higher_highs",
    },
    "SOL": {
        "price": 142.00,
        "support_levels": [135.0, 125.0, 110.0],
        "resistance_levels": [150.0, 165.0, 180.0],
        "indicators": {
            "RSI_14": 62.1,
            "MACD_signal": "bullish_cross",
            "EMA_20": 138.0,
            "EMA_50": 130.0,
            "volume_change_pct": 18.3,
            "ATR_14": 8.5,
        },
        "trend": "uptrend",
        "structure": "higher_highs",
    },
    "BNB": {
        "price": 620.00,
        "support_levels": [600.0, 580.0, 550.0],
        "resistance_levels": [650.0, 680.0, 720.0],
        "indicators": {
            "RSI_14": 45.1,
            "MACD_signal": "neutral",
            "EMA_20": 615.0,
            "EMA_50": 610.0,
            "volume_change_pct": -8.2,
            "ATR_14": 15.0,
        },
        "trend": "sideways",
        "structure": "range_bound",
    },
    "ARB": {
        "price": 1.20,
        "support_levels": [1.10, 1.00, 0.85],
        "resistance_levels": [1.30, 1.45, 1.60],
        "indicators": {
            "RSI_14": 52.0,
            "MACD_signal": "neutral",
            "EMA_20": 1.18,
            "EMA_50": 1.15,
            "volume_change_pct": 3.1,
            "ATR_14": 0.08,
        },
        "trend": "neutral",
        "structure": "consolidation",
    },
}

_DEFAULT = {
    "price": 100.0,
    "support_levels": [95.0, 90.0],
    "resistance_levels": [105.0, 110.0],
    "indicators": {
        "RSI_14": 50.0,
        "MACD_signal": "neutral",
        "EMA_20": 99.0,
        "EMA_50": 98.0,
        "volume_change_pct": 0.0,
        "ATR_14": 5.0,
    },
    "trend": "neutral",
    "structure": "undefined",
}


async def fetch_technical(
    asset: str,
    timeframes: list[str],
    mcp: Any | None = None,
) -> dict[str, Any]:
    """Fetch technical analysis data for an asset.

    If an MCPOrchestrator is provided, tries the MCP market server first.
    Falls back to built-in demo data.
    """
    if mcp is not None:
        try:
            from integrations.mcp_servers import MCPServerType

            result = await mcp._server(MCPServerType.MARKET).call(
                "get_technical",
                {"asset": asset, "timeframes": timeframes},
            )
            if result and isinstance(result, dict) and "price" in result:
                logger.debug("Technical data from MCP for %s", asset)
                result["timeframes_analyzed"] = timeframes
                return result
        except Exception:
            logger.debug("MCP technical fetch failed for %s, using demo", asset)

    data = _DEMO_DATA.get(asset.upper(), _DEFAULT).copy()
    data["timeframes_analyzed"] = timeframes
    return data
