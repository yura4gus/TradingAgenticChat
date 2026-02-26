"""News and social sentiment provider.

In production: calls news aggregation API for headlines, social sentiment,
trending topics relevant to the asset.
Stub implementation returns realistic demo data.
"""

from __future__ import annotations

from typing import Any

_DEMO_DATA: dict[str, list[dict[str, Any]]] = {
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
}


async def fetch_news(asset: str) -> list[dict[str, Any]]:
    """Fetch news and social sentiment for an asset.

    TODO: Replace with real news aggregation API call.
    """
    return _DEMO_DATA.get(asset.upper(), []).copy()
