"""News and social sentiment provider.

In production: calls social MCP server for headlines, social sentiment,
trending topics relevant to the asset.
Falls back to built-in demo data when MCP is unavailable.
"""

from __future__ import annotations

from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)

_DEMO_DATA: dict[str, list[dict[str, Any]]] = {
    "BTC": [
        {
            "title": "Bitcoin ETF inflows surge past $500M this week",
            "sentiment": "bullish",
            "source": "Bloomberg",
            "relevance": 0.95,
        },
        {
            "title": "BTC miner capitulation signals potential bottom",
            "sentiment": "neutral",
            "source": "Glassnode",
            "relevance": 0.82,
        },
        {
            "title": "Institutional allocators increasing BTC positions",
            "sentiment": "bullish",
            "source": "CoinDesk",
            "relevance": 0.78,
        },
    ],
    "ETH": [
        {
            "title": "Ethereum L2 TVL hits new all-time high",
            "sentiment": "bullish",
            "source": "CoinDesk",
            "relevance": 0.92,
        },
        {
            "title": "ETH staking yields stabilize around 4.2%",
            "sentiment": "neutral",
            "source": "The Block",
            "relevance": 0.78,
        },
        {
            "title": "Vitalik proposes new EIP for gas optimization",
            "sentiment": "bullish",
            "source": "Twitter/X",
            "relevance": 0.65,
        },
    ],
    "SOL": [
        {
            "title": "Solana DeFi TVL reaches new yearly high",
            "sentiment": "bullish",
            "source": "DeFi Llama",
            "relevance": 0.90,
        },
        {
            "title": "Jupiter DEX volume overtakes Uniswap on daily basis",
            "sentiment": "bullish",
            "source": "The Block",
            "relevance": 0.85,
        },
        {
            "title": "Solana mobile Chapter 2 pre-orders surge",
            "sentiment": "neutral",
            "source": "Decrypt",
            "relevance": 0.60,
        },
    ],
    "BNB": [
        {
            "title": "BNB Chain announces new DeFi incentive program",
            "sentiment": "bullish",
            "source": "BNB Chain Blog",
            "relevance": 0.85,
        },
        {
            "title": "Regulatory scrutiny on centralized exchange tokens continues",
            "sentiment": "bearish",
            "source": "Reuters",
            "relevance": 0.72,
        },
    ],
    "ARB": [
        {
            "title": "Arbitrum DAO approves new incentive program",
            "sentiment": "bullish",
            "source": "Arbitrum Blog",
            "relevance": 0.88,
        },
        {
            "title": "L2 competition intensifies as Base gains ground",
            "sentiment": "bearish",
            "source": "The Block",
            "relevance": 0.70,
        },
    ],
}


async def fetch_news(
    asset: str,
    mcp: Any | None = None,
) -> list[dict[str, Any]]:
    """Fetch news and social sentiment for an asset.

    If an MCPOrchestrator is provided, tries the MCP social server first.
    Falls back to built-in demo data.
    """
    if mcp is not None:
        try:
            from integrations.mcp_servers import MCPServerType

            result = await mcp._server(MCPServerType.SOCIAL).call(
                "get_news",
                {"asset": asset},
            )
            if result and isinstance(result, list):
                logger.debug("News data from MCP for %s", asset)
                return result
        except Exception:
            logger.debug("MCP news fetch failed for %s, using demo", asset)

    return _DEMO_DATA.get(asset.upper(), []).copy()
