"""Onchain & flow data provider — quick stats, flow pressure, whales, token onchain."""

from __future__ import annotations

from integrations.mcp_servers import MCPServerType
from logging_config import get_logger
from mcp_bus._base_provider import BaseProvider
from mcp_bus.market_data import compute_flow_from_ticker, fetch_24h_ticker
from mcp_bus.price_fetcher import fetch_live_price
from models.widgets import (
    BuySellPressure,
    CardMeta,
    CreatorInfo,
    FlowPressureCard,
    FlowPressureEntry,
    QuickStatsCard,
    SupplyTier,
    TokenOnchainCard,
    WhaleTrackerCard,
    WhaleTransaction,
)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Demo fallback data
# ---------------------------------------------------------------------------

_DEMO_WHALE_FLOWS: dict[str, dict] = {
    "BTC": {"inflow": 85_000_000, "outflow": -62_000_000, "net": 23_000_000},
    "ETH": {"inflow": 12_400_000, "outflow": -8_200_000, "net": 4_200_000},
    "SOL": {"inflow": 28_000_000, "outflow": -15_000_000, "net": 13_000_000},
    "BNB": {"inflow": 5_600_000, "outflow": -7_200_000, "net": -1_600_000},
    "ARB": {"inflow": 1_200_000, "outflow": -800_000, "net": 400_000},
}

_DEMO_WHALE_TXS: dict[str, list[WhaleTransaction]] = {
    "BTC": [
        WhaleTransaction(
            address_short="bc1q...m4k",
            destination="Coinbase",
            amount_usd=12_500_000,
            signal="Sell signal",
            signal_icon="warning",
        ),
        WhaleTransaction(
            address_short="bc1q...p7r",
            destination="Cold wallet",
            amount_usd=45_000_000,
            signal="Accumulation",
            signal_icon="check",
        ),
        WhaleTransaction(
            address_short="3J98...xQF",
            destination="Unknown",
            amount_usd=8_200_000,
            signal="Watch",
            signal_icon="question",
        ),
    ],
    "ETH": [
        WhaleTransaction(
            address_short="0x7a3...f2d",
            destination="Binance",
            amount_usd=4_200_000,
            signal="Sell signal",
            signal_icon="warning",
        ),
        WhaleTransaction(
            address_short="0x9c1...a8b",
            destination="Cold wallet",
            amount_usd=8_100_000,
            signal="Accumulation",
            signal_icon="check",
        ),
        WhaleTransaction(
            address_short="0x2d4...e7c",
            destination="Unknown",
            amount_usd=2_800_000,
            signal="Watch",
            signal_icon="question",
        ),
    ],
    "SOL": [
        WhaleTransaction(
            address_short="DRpb...v4K",
            destination="Raydium",
            amount_usd=6_500_000,
            signal="DeFi move",
            signal_icon="check",
        ),
        WhaleTransaction(
            address_short="5eyq...n8M",
            destination="Binance",
            amount_usd=3_200_000,
            signal="Sell signal",
            signal_icon="warning",
        ),
        WhaleTransaction(
            address_short="HN7c...bQP",
            destination="Cold wallet",
            amount_usd=18_000_000,
            signal="Accumulation",
            signal_icon="check",
        ),
    ],
}

_DEMO_FLOW_DATA: dict[str, dict] = {
    "BTC": {
        "bias": "bearish",
        "strength": 42,
        "flows": [
            FlowPressureEntry(
                timeframe="5m",
                buy_volume=8_000_000,
                sell_volume=12_000_000,
                net_flow=-4_000_000,
                buy_pct=40,
                sell_pct=60,
            ),
            FlowPressureEntry(
                timeframe="1h",
                buy_volume=85_000_000,
                sell_volume=95_000_000,
                net_flow=-10_000_000,
                buy_pct=47,
                sell_pct=53,
            ),
            FlowPressureEntry(
                timeframe="4h",
                buy_volume=320_000_000,
                sell_volume=380_000_000,
                net_flow=-60_000_000,
                buy_pct=46,
                sell_pct=54,
            ),
            FlowPressureEntry(
                timeframe="24h",
                buy_volume=1_500_000_000,
                sell_volume=1_650_000_000,
                net_flow=-150_000_000,
                buy_pct=48,
                sell_pct=52,
            ),
        ],
        "large_buy": 38,
        "large_sell": 52,
    },
    "ETH": {
        "bias": "bullish",
        "strength": 65,
        "flows": [
            FlowPressureEntry(
                timeframe="5m",
                buy_volume=2_400_000,
                sell_volume=1_800_000,
                net_flow=600_000,
                buy_pct=57,
                sell_pct=43,
            ),
            FlowPressureEntry(
                timeframe="1h",
                buy_volume=18_000_000,
                sell_volume=14_500_000,
                net_flow=3_500_000,
                buy_pct=55,
                sell_pct=45,
            ),
            FlowPressureEntry(
                timeframe="4h",
                buy_volume=65_000_000,
                sell_volume=52_000_000,
                net_flow=13_000_000,
                buy_pct=56,
                sell_pct=44,
            ),
            FlowPressureEntry(
                timeframe="24h",
                buy_volume=320_000_000,
                sell_volume=280_000_000,
                net_flow=40_000_000,
                buy_pct=53,
                sell_pct=47,
            ),
        ],
        "large_buy": 47,
        "large_sell": 31,
    },
    "SOL": {
        "bias": "bullish",
        "strength": 72,
        "flows": [
            FlowPressureEntry(
                timeframe="5m",
                buy_volume=1_800_000,
                sell_volume=1_100_000,
                net_flow=700_000,
                buy_pct=62,
                sell_pct=38,
            ),
            FlowPressureEntry(
                timeframe="1h",
                buy_volume=12_000_000,
                sell_volume=8_500_000,
                net_flow=3_500_000,
                buy_pct=59,
                sell_pct=41,
            ),
            FlowPressureEntry(
                timeframe="4h",
                buy_volume=42_000_000,
                sell_volume=28_000_000,
                net_flow=14_000_000,
                buy_pct=60,
                sell_pct=40,
            ),
            FlowPressureEntry(
                timeframe="24h",
                buy_volume=180_000_000,
                sell_volume=140_000_000,
                net_flow=40_000_000,
                buy_pct=56,
                sell_pct=44,
            ),
        ],
        "large_buy": 55,
        "large_sell": 22,
    },
    "BNB": {
        "bias": "neutral",
        "strength": 50,
        "flows": [
            FlowPressureEntry(
                timeframe="5m",
                buy_volume=800_000,
                sell_volume=820_000,
                net_flow=-20_000,
                buy_pct=49,
                sell_pct=51,
            ),
            FlowPressureEntry(
                timeframe="1h",
                buy_volume=5_500_000,
                sell_volume=5_800_000,
                net_flow=-300_000,
                buy_pct=49,
                sell_pct=51,
            ),
            FlowPressureEntry(
                timeframe="4h",
                buy_volume=22_000_000,
                sell_volume=21_000_000,
                net_flow=1_000_000,
                buy_pct=51,
                sell_pct=49,
            ),
            FlowPressureEntry(
                timeframe="24h",
                buy_volume=95_000_000,
                sell_volume=98_000_000,
                net_flow=-3_000_000,
                buy_pct=49,
                sell_pct=51,
            ),
        ],
        "large_buy": 28,
        "large_sell": 30,
    },
}


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class OnchainProvider(BaseProvider):
    """Quick stats, flow pressure, whale tracker, token onchain data."""

    async def get_quick_stats(self, asset: str) -> QuickStatsCard:
        """Build a QUICK_STATS card. Chain: MCP → CoinGecko → Binance → LLM → demo."""
        # 1. RateXAI market server
        real = await self._server(MCPServerType.MARKET).call("get_quick_stats", {"asset": asset})
        if real and isinstance(real, dict) and "price" in real:
            try:
                return QuickStatsCard(
                    asset=asset,
                    price=real["price"],
                    change_24h_pct=real.get("change_24h_pct", 0),
                    volume_24h=real.get("volume_24h", 0),
                    market_cap=real.get("market_cap", 0),
                    ath=real.get("ath", 0),
                    ath_change_pct=real.get("ath_change_pct", 0),
                    rank=real.get("rank", 0),
                    circulating_supply=real.get("circulating_supply", 0),
                    fdv=real.get("fdv", 0),
                    meta=CardMeta(confidence=95, updated_ago="live", data_source="mcp"),
                )
            except Exception:
                logger.debug("Failed to parse real quick stats for %s", asset)

        # 2. CoinGecko live
        live = await fetch_live_price(asset)
        if live and live.get("price"):
            return QuickStatsCard(
                asset=asset,
                price=live["price"],
                change_24h_pct=live.get("change_24h_pct") or 0,
                volume_24h=live.get("volume_24h") or 0,
                market_cap=live.get("market_cap") or 0,
                ath=live.get("ath") or 0,
                ath_change_pct=live.get("ath_change_pct") or 0,
                rank=live.get("rank") or 0,
                circulating_supply=live.get("circulating_supply") or 0,
                fdv=live.get("fdv") or 0,
                meta=CardMeta(
                    source_count=1, confidence=90, updated_ago="live — CoinGecko", data_source="mcp"
                ),
            )

        # 3. Binance 24h ticker
        ticker = await fetch_24h_ticker(asset)
        if ticker and ticker.get("lastPrice"):
            try:
                return QuickStatsCard(
                    asset=asset,
                    price=float(ticker["lastPrice"]),
                    change_24h_pct=float(ticker.get("priceChangePercent", 0)),
                    volume_24h=float(ticker.get("quoteVolume", 0)),
                    market_cap=0,
                    ath=0,
                    ath_change_pct=0,
                    rank=0,
                    circulating_supply=0,
                    fdv=0,
                    meta=CardMeta(
                        source_count=1,
                        confidence=88,
                        updated_ago="live — Binance",
                        data_source="binance",
                    ),
                )
            except (ValueError, TypeError):
                pass

        # 4. LLM research
        llm_result = await self._try_llm_widget("QUICK_STATS", asset, QuickStatsCard)
        if llm_result:
            return llm_result

        # 5. Demo
        return QuickStatsCard(
            asset=asset,
            price=0,
            change_24h_pct=0,
            volume_24h=0,
            market_cap=0,
            ath=0,
            ath_change_pct=0,
            rank=0,
            circulating_supply=0,
            fdv=0,
            meta=CardMeta(confidence=0, updated_ago="no data available", data_source="demo"),
        )

    async def get_flow_pressure(self, asset: str, price_context: str = "") -> FlowPressureCard:
        """Build a FLOW_PRESSURE card."""
        # 1. RateXAI
        real = await self._server(MCPServerType.MARKET).call("get_flow_pressure", {"asset": asset})
        if real and isinstance(real, dict) and "overall_bias" in real:
            try:
                card = FlowPressureCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real flow pressure for %s", asset)

        # 2. Binance ticker → flow
        ticker = await fetch_24h_ticker(asset)
        if ticker:
            flow = compute_flow_from_ticker(ticker)
            if flow:
                try:
                    bp, sp = flow["buy_pct_24h"], flow["sell_pct_24h"]
                    flow_entries = [
                        FlowPressureEntry(
                            timeframe="1h",
                            buy_volume=round(flow["buy_volume_24h"] / 24),
                            sell_volume=round(flow["sell_volume_24h"] / 24),
                            net_flow=round(flow["net_flow_24h"] / 24),
                            buy_pct=round(bp, 1),
                            sell_pct=round(sp, 1),
                        ),
                        FlowPressureEntry(
                            timeframe="4h",
                            buy_volume=round(flow["buy_volume_24h"] / 6),
                            sell_volume=round(flow["sell_volume_24h"] / 6),
                            net_flow=round(flow["net_flow_24h"] / 6),
                            buy_pct=round(bp, 1),
                            sell_pct=round(sp, 1),
                        ),
                        FlowPressureEntry(
                            timeframe="24h",
                            buy_volume=round(flow["buy_volume_24h"]),
                            sell_volume=round(flow["sell_volume_24h"]),
                            net_flow=round(flow["net_flow_24h"]),
                            buy_pct=round(bp, 1),
                            sell_pct=round(sp, 1),
                        ),
                    ]
                    tc = flow.get("trade_count_24h", 0)
                    large_buy = max(1, int(tc * 0.001 * bp / 100))
                    large_sell = max(1, int(tc * 0.001 * sp / 100))
                    return FlowPressureCard(
                        asset=asset,
                        overall_bias=flow["overall_bias"],
                        bias_strength=flow["bias_strength"],
                        flows=flow_entries,
                        large_orders_buy=large_buy,
                        large_orders_sell=large_sell,
                        meta=CardMeta(
                            source_count=1,
                            confidence=85,
                            updated_ago="live — Binance",
                            data_source="binance",
                        ),
                    )
                except Exception:
                    logger.debug("Failed to build flow pressure from Binance for %s", asset)

        # 3. LLM research
        price_context = await self._ensure_price_context(asset, price_context)
        llm_result = await self._try_llm_widget(
            "FLOW_PRESSURE", asset, FlowPressureCard, price_context
        )
        if llm_result:
            return llm_result

        # 4. Demo
        d = _DEMO_FLOW_DATA.get(
            asset.upper(),
            {
                "bias": "neutral",
                "strength": 50,
                "flows": [
                    FlowPressureEntry(
                        timeframe="24h",
                        buy_volume=1_000_000,
                        sell_volume=1_000_000,
                        net_flow=0,
                        buy_pct=50,
                        sell_pct=50,
                    )
                ],
                "large_buy": 10,
                "large_sell": 10,
            },
        )
        return FlowPressureCard(
            asset=asset,
            overall_bias=d["bias"],
            bias_strength=d["strength"],
            flows=d["flows"],
            large_orders_buy=d["large_buy"],
            large_orders_sell=d["large_sell"],
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_whale_tracker(self, asset: str, price_context: str = "") -> WhaleTrackerCard:
        """Build a WHALE_TRACKER card."""
        # 1. RateXAI onchain
        real = await self._server(MCPServerType.ONCHAIN).call("get_whale_tracker", {"asset": asset})
        if real and isinstance(real, dict) and "inflow_24h" in real:
            try:
                card = WhaleTrackerCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real whale data for %s", asset)

        # 2. LLM research
        price_context = await self._ensure_price_context(asset, price_context)
        llm_result = await self._try_llm_widget(
            "WHALE_TRACKER", asset, WhaleTrackerCard, price_context
        )
        if llm_result:
            return llm_result

        # 3. Demo
        flows = _DEMO_WHALE_FLOWS.get(
            asset.upper(), {"inflow": 1_000_000, "outflow": -500_000, "net": 500_000}
        )
        txs = _DEMO_WHALE_TXS.get(
            asset.upper(),
            [
                WhaleTransaction(
                    address_short="0x???...???",
                    destination="Exchange",
                    amount_usd=1_000_000,
                    signal="Watch",
                    signal_icon="question",
                ),
            ],
        )
        return WhaleTrackerCard(
            asset=asset,
            supply_distribution=[
                SupplyTier(label="Whales", emoji="whale", range_label=">1M", pct=68.2),
                SupplyTier(label="Sharks", emoji="shark", range_label="100K-1M", pct=15.4),
                SupplyTier(label="Fish", emoji="fish", range_label="10K-100K", pct=11.2),
                SupplyTier(label="Shrimp", emoji="shrimp", range_label="<10K", pct=5.2),
            ],
            inflow_24h=flows["inflow"],
            outflow_24h=flows["outflow"],
            net_flow_24h=flows["net"],
            notable_txs=txs,
            meta=CardMeta(confidence=30, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_token_onchain(self, asset: str) -> TokenOnchainCard:
        """Build a TOKEN_ONCHAIN card for small/new cap tokens."""
        llm_result = await self._try_llm_widget("TOKEN_ONCHAIN", asset, TokenOnchainCard)
        if llm_result:
            return llm_result

        return TokenOnchainCard(
            asset=asset,
            creator=CreatorInfo(
                address_short="0x7a3...f2d",
                twitter=f"@{asset.lower()}creator",
                twitter_followers=42_000,
                team_wallets=3,
                team_holdings_pct=4.2,
                last_team_sell_days=12,
            ),
            buy_sell_pressure=[
                BuySellPressure(period="1H", buy_pct=62, sell_pct=38),
                BuySellPressure(period="24H", buy_pct=71, sell_pct=29),
                BuySellPressure(period="7D", buy_pct=58, sell_pct=42),
                BuySellPressure(period="30D", buy_pct=67, sell_pct=33),
            ],
            risk_flags=[
                {"icon": "check", "text": "No honeypot detected"},
                {"icon": "check", "text": "Liquidity locked (180 days)"},
                {"icon": "warning", "text": "Top 10 holders own 45%"},
                {"icon": "x", "text": "No audit"},
            ],
            safety_score=72,
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )
