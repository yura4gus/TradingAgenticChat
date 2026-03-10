"""Real-time price fetcher using CoinGecko free API.

Provides live market data to anchor LLM-generated widgets with real prices.
Falls back gracefully when the API is unavailable.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from logging_config import get_logger

logger = get_logger(__name__)

# CoinGecko free API (no key required, 10-30 req/min)
_BASE_URL = "https://api.coingecko.com/api/v3"

# Symbol -> CoinGecko ID mapping (extend as needed)
_SYMBOL_TO_ID: dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "ADA": "cardano",
    "AVAX": "avalanche-2",
    "DOGE": "dogecoin",
    "DOT": "polkadot",
    "MATIC": "matic-network",
    "LINK": "chainlink",
    "UNI": "uniswap",
    "ATOM": "cosmos",
    "LTC": "litecoin",
    "NEAR": "near",
    "ARB": "arbitrum",
    "OP": "optimism",
    "APT": "aptos",
    "SUI": "sui",
    "TIA": "celestia",
    "SEI": "sei-network",
    "INJ": "injective-protocol",
    "FET": "fetch-ai",
    "RENDER": "render-token",
    "WIF": "dogwifcoin",
    "PEPE": "pepe",
    "PENDLE": "pendle",
    "JUP": "jupiter-exchange-solana",
    "W": "wormhole",
    "STRK": "starknet",
    "TRX": "tron",
    "TON": "the-open-network",
    "SHIB": "shiba-inu",
    "FTM": "fantom",
    "AAVE": "aave",
    "MKR": "maker",
    "CRV": "curve-dao-token",
    "STX": "blockstack",
    "RUNE": "thorchain",
    "IMX": "immutable-x",
    "FIL": "filecoin",
    "GRT": "the-graph",
    "HBAR": "hedera-hashgraph",
}

# Simple in-memory cache: {symbol: (data, timestamp)}
_cache: dict[str, tuple[dict[str, Any], float]] = {}
_CACHE_TTL = 60  # seconds


async def fetch_live_price(symbol: str) -> dict[str, Any] | None:
    """Fetch real-time market data for a single asset.

    Returns dict with keys:
        price, change_24h_pct, volume_24h, market_cap, ath, ath_change_pct,
        rank, circulating_supply, fdv, high_24h, low_24h, last_updated
    or None on failure.
    """
    symbol = symbol.upper().strip()
    coin_id = _SYMBOL_TO_ID.get(symbol)
    if not coin_id:
        logger.warning("No CoinGecko mapping for symbol: %s", symbol)
        return None

    # Check cache
    cached = _cache.get(symbol)
    if cached:
        data, ts = cached
        if time.time() - ts < _CACHE_TTL:
            return data

    url = f"{_BASE_URL}/coins/{coin_id}"
    params = {
        "localization": "false",
        "tickers": "false",
        "community_data": "false",
        "developer_data": "false",
        "sparkline": "false",
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            raw = resp.json()

        md = raw.get("market_data", {})
        result: dict[str, Any] = {
            "symbol": symbol,
            "price": md.get("current_price", {}).get("usd"),
            "change_24h_pct": md.get("price_change_percentage_24h"),
            "volume_24h": md.get("total_volume", {}).get("usd"),
            "market_cap": md.get("market_cap", {}).get("usd"),
            "ath": md.get("ath", {}).get("usd"),
            "ath_change_pct": md.get("ath_change_percentage", {}).get("usd"),
            "rank": raw.get("market_cap_rank"),
            "circulating_supply": md.get("circulating_supply"),
            "total_supply": md.get("total_supply"),
            "fdv": md.get("fully_diluted_valuation", {}).get("usd"),
            "high_24h": md.get("high_24h", {}).get("usd"),
            "low_24h": md.get("low_24h", {}).get("usd"),
            "last_updated": raw.get("last_updated", ""),
        }

        # Validate we got a price
        if result["price"] is None:
            logger.warning("CoinGecko returned no price for %s", symbol)
            return None

        _cache[symbol] = (result, time.time())
        logger.info(
            "Fetched live price for %s: $%.2f (24h: %+.1f%%)",
            symbol,
            result["price"],
            result.get("change_24h_pct") or 0,
        )
        return result

    except httpx.HTTPStatusError as exc:
        logger.warning("CoinGecko HTTP %s for %s: %s", exc.response.status_code, symbol, exc)
        return None
    except Exception as exc:
        logger.warning("CoinGecko fetch failed for %s: %s", symbol, exc)
        return None


def build_price_context(data: dict[str, Any]) -> str:
    """Build a price context string from fetched data for LLM injection.

    This context anchors the LLM to real current prices.
    """
    symbol = data.get("symbol", "?")
    price = data.get("price", 0)
    change = data.get("change_24h_pct", 0) or 0
    vol = data.get("volume_24h", 0) or 0
    mcap = data.get("market_cap", 0) or 0
    ath = data.get("ath", 0) or 0
    ath_chg = data.get("ath_change_pct", 0) or 0
    rank = data.get("rank", "?")
    supply = data.get("circulating_supply", 0) or 0
    fdv = data.get("fdv", 0) or 0
    high_24h = data.get("high_24h", 0) or 0
    low_24h = data.get("low_24h", 0) or 0
    last_updated = data.get("last_updated", "unknown")

    return (
        f"LIVE MARKET DATA (source: CoinGecko, updated: {last_updated}):\n"
        f"- {symbol} current price: ${price:,.2f}\n"
        f"- 24h change: {change:+.2f}%\n"
        f"- 24h high/low: ${high_24h:,.2f} / ${low_24h:,.2f}\n"
        f"- 24h volume: ${vol:,.0f}\n"
        f"- Market cap: ${mcap:,.0f}\n"
        f"- ATH: ${ath:,.2f} ({ath_chg:+.1f}% from ATH)\n"
        f"- Rank: #{rank}\n"
        f"- Circulating supply: {supply:,.0f}\n"
        f"- FDV: ${fdv:,.0f}\n"
        f"\nCRITICAL: Use these EXACT values as anchors. "
        f"The current price is ${price:,.2f} — do NOT deviate from this. "
        f"All support/resistance levels, indicators, and flow amounts "
        f"must be consistent with this price."
    )
