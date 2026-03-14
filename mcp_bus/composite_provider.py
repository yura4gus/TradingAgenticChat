"""Composite data provider — BTC analysis, portfolio, auto-widgets."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from logging_config import get_logger
from mcp_bus._base_provider import BaseProvider
from mcp_bus.price_fetcher import build_price_context, fetch_live_price
from models.widgets import (
    BtcAnalysisCard,
    CardMeta,
    KeyLevel,
    PortfolioAnalysisCard,
    PortfolioHolding,
    QuickStatsCard,
    RebalanceSuggestion,
    Scenario,
)

if TYPE_CHECKING:
    from mcp_bus.onchain_provider import OnchainProvider
    from mcp_bus.sentiment_provider import SentimentProvider
    from mcp_bus.technical_provider import TechnicalProvider

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Demo data for BTC analysis
# ---------------------------------------------------------------------------

_DEMO_ASSET_DATA: dict[str, dict] = {
    "BTC": {
        "price": 86_500,
        "sentiment": 4.5,
        "dominance": 58,
        "rsi": 45.7,
        "mood": 45,
        "mood_label": "Cautious",
        "levels": [
            KeyLevel(price=95_000, label="Fibo 50% (major)", level_type="resistance"),
            KeyLevel(price=91_000, label="Structure high", level_type="resistance"),
            KeyLevel(price=88_500, label="Local resistance", level_type="resistance"),
            KeyLevel(price=86_500, label="Current price", level_type="current"),
            KeyLevel(price=84_000, label="Daily pivot", level_type="support"),
            KeyLevel(price=80_000, label="Strong support", level_type="support"),
            KeyLevel(price=74_000, label="Channel bottom", level_type="support"),
        ],
        "scenarios": [
            Scenario(
                name="Base",
                probability_pct=55,
                emoji="chart_with_upwards_trend",
                description="Range $82-90K, consolidation",
            ),
            Scenario(
                name="Bear",
                probability_pct=25,
                emoji="chart_with_downwards_trend",
                description="Break $80K -> $74-76K target",
            ),
            Scenario(
                name="Bull",
                probability_pct=20,
                emoji="rocket",
                description="Break $91K -> $95K+ test",
            ),
        ],
    },
    "ETH": {
        "price": 2_100,
        "sentiment": 3.8,
        "dominance": 17,
        "rsi": 42.3,
        "mood": 38,
        "mood_label": "Cautious",
        "levels": [
            KeyLevel(price=2_500, label="Structure high", level_type="resistance"),
            KeyLevel(price=2_350, label="Fibo 38.2%", level_type="resistance"),
            KeyLevel(price=2_250, label="Local resistance", level_type="resistance"),
            KeyLevel(price=2_100, label="Current price", level_type="current"),
            KeyLevel(price=1_980, label="Strong support", level_type="support"),
            KeyLevel(price=1_850, label="Fibo 61.8%", level_type="support"),
            KeyLevel(price=1_700, label="Channel bottom", level_type="support"),
        ],
        "scenarios": [
            Scenario(
                name="Base",
                probability_pct=50,
                emoji="chart_with_upwards_trend",
                description="Range $1.9-2.3K, weak recovery",
            ),
            Scenario(
                name="Bear",
                probability_pct=30,
                emoji="chart_with_downwards_trend",
                description="Lose $1.9K -> $1.7K target",
            ),
            Scenario(
                name="Bull",
                probability_pct=20,
                emoji="rocket",
                description="Break $2.3K -> $2.5K test",
            ),
        ],
    },
    "SOL": {
        "price": 128,
        "sentiment": 5.2,
        "dominance": 3.5,
        "rsi": 52.1,
        "mood": 55,
        "mood_label": "Neutral",
        "levels": [
            KeyLevel(price=155, label="Structure high", level_type="resistance"),
            KeyLevel(price=142, label="Fibo 38.2%", level_type="resistance"),
            KeyLevel(price=135, label="Local resistance", level_type="resistance"),
            KeyLevel(price=128, label="Current price", level_type="current"),
            KeyLevel(price=118, label="Local support", level_type="support"),
            KeyLevel(price=110, label="Strong support", level_type="support"),
            KeyLevel(price=95, label="Channel bottom", level_type="support"),
        ],
        "scenarios": [
            Scenario(
                name="Base",
                probability_pct=45,
                emoji="chart_with_upwards_trend",
                description="Range $115-140, consolidation",
            ),
            Scenario(
                name="Bull",
                probability_pct=30,
                emoji="rocket",
                description="Break $142 -> $155+ target",
            ),
            Scenario(
                name="Bear",
                probability_pct=25,
                emoji="chart_with_downwards_trend",
                description="Lose $118 -> $95-110 target",
            ),
        ],
    },
    "BNB": {
        "price": 595,
        "sentiment": 3.8,
        "dominance": 4.2,
        "rsi": 45.1,
        "mood": 40,
        "mood_label": "Cautious",
        "levels": [
            KeyLevel(price=680, label="ATH zone", level_type="resistance"),
            KeyLevel(price=640, label="Structure high", level_type="resistance"),
            KeyLevel(price=620, label="Local resistance", level_type="resistance"),
            KeyLevel(price=595, label="Current price", level_type="current"),
            KeyLevel(price=570, label="Psychological", level_type="support"),
            KeyLevel(price=550, label="Strong support", level_type="support"),
            KeyLevel(price=520, label="Channel bottom", level_type="support"),
        ],
        "scenarios": [
            Scenario(
                name="Base",
                probability_pct=55,
                emoji="chart_with_upwards_trend",
                description="Range $560-630, choppy",
            ),
            Scenario(
                name="Bear",
                probability_pct=30,
                emoji="chart_with_downwards_trend",
                description="Lose $550 -> $520 target",
            ),
            Scenario(
                name="Bull",
                probability_pct=15,
                emoji="rocket",
                description="Break $640 -> $680 test",
            ),
        ],
    },
}

_DEFAULT_ASSET = {
    "price": 0,
    "sentiment": 0,
    "dominance": 0,
    "rsi": 50,
    "mood": 50,
    "mood_label": "N/A",
    "levels": [
        KeyLevel(price=0, label="No data available", level_type="current"),
    ],
    "scenarios": [
        Scenario(
            name="N/A",
            probability_pct=100,
            emoji="warning",
            description="No live data — demo placeholder",
        ),
    ],
}


class CompositeProvider(BaseProvider):
    """BTC analysis, portfolio analysis, and auto-widgets (cross-domain)."""

    def __init__(self, *args, technical=None, onchain=None, sentiment=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._technical: TechnicalProvider | None = technical
        self._onchain: OnchainProvider | None = onchain
        self._sentiment: SentimentProvider | None = sentiment

    async def get_btc_analysis(self, asset: str = "BTC") -> BtcAnalysisCard:
        """Build a comprehensive analysis card for any asset."""
        price_context = await self._ensure_price_context(asset)
        llm_result = await self._try_llm_widget(
            "BTC_ANALYSIS", asset, BtcAnalysisCard, price_context
        )
        if llm_result:
            return llm_result

        asset_upper = asset.upper()
        is_known_demo = asset_upper in _DEMO_ASSET_DATA
        d = _DEMO_ASSET_DATA.get(asset_upper, _DEFAULT_ASSET)
        if not is_known_demo:
            logger.warning(
                "No demo data for %s — returning placeholder",
                asset_upper,
                extra={"event": "demo_data_placeholder", "asset": asset_upper},
            )
        else:
            logger.info(
                "Returning demo data for %s (no live provider available)",
                asset_upper,
                extra={"event": "demo_data_fallback", "asset": asset_upper},
            )
        updated_ago = (
            "demo — static sample data, not real-time"
            if is_known_demo
            else "demo — no data available for this asset"
        )
        return BtcAnalysisCard(
            asset=asset,
            current_price=d["price"],
            sentiment_score=d["sentiment"],
            dominance_pct=d["dominance"],
            rsi_daily=d["rsi"],
            mood_score=d["mood"],
            mood_label=d["mood_label"],
            key_levels=d["levels"],
            scenarios=d["scenarios"],
            meta=CardMeta(confidence=10 if not is_known_demo else 25, updated_ago=updated_ago, data_source="demo"),
        )

    async def get_portfolio_analysis(self, user_id: str) -> PortfolioAnalysisCard:
        """Build a PORTFOLIO_ANALYSIS card."""
        llm_result = await self._try_llm_widget(
            "PORTFOLIO_ANALYSIS", "PORTFOLIO", PortfolioAnalysisCard
        )
        if llm_result:
            return llm_result

        logger.info(
            "Returning demo portfolio data (no live provider available)",
            extra={"event": "demo_data_fallback", "asset": "PORTFOLIO"},
        )
        return PortfolioAnalysisCard(
            total_value_usd=47_230,
            mtd_change_pct=12.4,
            holdings=[
                PortfolioHolding(symbol="BTC", allocation_pct=45, value_usd=21_253),
                PortfolioHolding(symbol="ETH", allocation_pct=28, value_usd=13_224),
                PortfolioHolding(symbol="SOL", allocation_pct=15, value_usd=7_084),
                PortfolioHolding(symbol="Other", allocation_pct=12, value_usd=5_669),
            ],
            risk_notes=[
                "Concentration: 73% in top 2 assets",
                "Correlation: High (BTC-ETH 0.87)",
                "Volatility exposure: Medium",
            ],
            rebalance_suggestions=[
                RebalanceSuggestion(action="Reduce BTC by 5%", reason="Add stables (hedge)"),
                RebalanceSuggestion(
                    action="Reduce ETH by 3%", reason="Add SOL (lower correlation)"
                ),
            ],
            meta=CardMeta(confidence=25, updated_ago="demo — static sample data, not real-time", data_source="demo"),
        )

    async def get_auto_widgets(self, asset: str) -> dict:
        """V7.0 core flow: fetch all dashboard widgets in parallel.

        Phase 0: CoinGecko live price (shared anchor).
        Phase 1: QUICK_STATS from live data.
        Phase 2: Remaining widgets in parallel.
        """
        if not self._onchain or not self._sentiment or not self._technical:
            raise RuntimeError(
                "CompositeProvider requires technical/onchain/sentiment sub-providers"
            )

        # Phase 0: live price
        live_data = await fetch_live_price(asset)

        if live_data and live_data.get("price"):
            quick_stats = QuickStatsCard(
                asset=asset,
                price=live_data["price"],
                change_24h_pct=live_data.get("change_24h_pct") or 0,
                volume_24h=live_data.get("volume_24h") or 0,
                market_cap=live_data.get("market_cap") or 0,
                ath=live_data.get("ath") or 0,
                ath_change_pct=live_data.get("ath_change_pct") or 0,
                rank=live_data.get("rank") or 0,
                circulating_supply=live_data.get("circulating_supply") or 0,
                fdv=live_data.get("fdv") or 0,
                meta=CardMeta(
                    source_count=1, confidence=90, updated_ago="live — CoinGecko", data_source="mcp"
                ),
            )
            price_context = build_price_context(live_data)
        else:
            quick_stats = await self._onchain.get_quick_stats(asset)
            price_context = (
                f"Current {asset} price: ${quick_stats.price:,.2f}, "
                f"24h change: {quick_stats.change_24h_pct:+.1f}%, "
                f"market cap: ${quick_stats.market_cap:,.0f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )

        # Phase 2: parallel
        flow, mood, levels, indicators, whales = await asyncio.gather(
            self._onchain.get_flow_pressure(asset, price_context=price_context),
            self._sentiment.get_market_mood(asset, price_context=price_context),
            self._technical.get_levels(asset, price_context=price_context),
            self._technical.get_indicators(asset, price_context=price_context),
            self._onchain.get_whale_tracker(asset, price_context=price_context),
        )

        return {
            "QUICK_STATS": quick_stats,
            "FLOW_PRESSURE": flow,
            "MARKET_MOOD": mood,
            "LEVELS": levels,
            "INDICATORS": indicators,
            "WHALE_ACTIVITY": whales,
        }
