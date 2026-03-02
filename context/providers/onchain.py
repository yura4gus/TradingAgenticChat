"""On-chain data provider.

In production: calls onchain analytics API for smart money flows,
liquidity data, whale activity, DEX volumes.
Stub implementation returns realistic demo data.
"""

from __future__ import annotations

from typing import Any

_DEMO_DATA: dict[str, dict[str, Any]] = {
    "BTC": {
        "net_flow_exchanges_24h": -45000.0,
        "whale_transactions_24h": 85,
        "smart_money_sentiment": "accumulating",
        "dex_volume_24h": 0,
        "liquidity_depth_pct": 5.1,
        "top_holders_change_7d": "+0.2%",
        "gas_avg_gwei": 0,
    },
    "ETH": {
        "net_flow_exchanges_24h": -12500.0,
        "whale_transactions_24h": 28,
        "smart_money_sentiment": "accumulating",
        "dex_volume_24h": 2_800_000_000,
        "liquidity_depth_pct": 3.2,
        "top_holders_change_7d": "+0.8%",
        "gas_avg_gwei": 25,
    },
    "SOL": {
        "net_flow_exchanges_24h": -8200.0,
        "whale_transactions_24h": 42,
        "smart_money_sentiment": "bullish",
        "dex_volume_24h": 1_200_000_000,
        "liquidity_depth_pct": 2.8,
        "top_holders_change_7d": "+1.5%",
        "gas_avg_gwei": 0,
    },
    "BNB": {
        "net_flow_exchanges_24h": 5200.0,
        "whale_transactions_24h": 12,
        "smart_money_sentiment": "neutral",
        "dex_volume_24h": 450_000_000,
        "liquidity_depth_pct": 2.1,
        "top_holders_change_7d": "-0.3%",
        "gas_avg_gwei": 3,
    },
    "ARB": {
        "net_flow_exchanges_24h": 1500.0,
        "whale_transactions_24h": 8,
        "smart_money_sentiment": "neutral",
        "dex_volume_24h": 320_000_000,
        "liquidity_depth_pct": 1.5,
        "top_holders_change_7d": "-0.1%",
        "gas_avg_gwei": 0,
    },
}

_DEFAULT: dict[str, Any] = {
    "net_flow_exchanges_24h": 0.0,
    "whale_transactions_24h": 0,
    "smart_money_sentiment": "unknown",
    "dex_volume_24h": 0,
    "liquidity_depth_pct": 0.0,
}


async def fetch_onchain(asset: str) -> dict[str, Any]:
    """Fetch on-chain metrics for an asset.

    TODO: Replace with real onchain analytics API call.
    """
    return _DEMO_DATA.get(asset.upper(), _DEFAULT).copy()
