"""MCP Orchestrator — single context bus for all widget data.

Aggregates data from all providers and builds typed card objects.
Fallback chain: RateXAI MCP servers → Binance/CoinGecko real data → LLM research → demo data.

When ``attach_llm_research`` is called, the orchestrator gains the ability
to use a live LLM (e.g. Claude Sonnet) as an intermediate research layer
that generates realistic, context-aware widget data.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from integrations.mcp_servers import MCPServerClient, MCPServerType, create_mcp_servers
from logging_config import get_logger
from mcp_bus.market_data import (
    compute_all_indicators,
    compute_flow_from_ticker,
    compute_levels_from_ohlcv,
    fetch_24h_ticker,
    fetch_all_market_data,
    fetch_fear_greed,
    fetch_ohlcv,
)
from mcp_bus.price_fetcher import fetch_live_price, build_price_context

if TYPE_CHECKING:
    from llm.research import LLMResearchProvider
from models.widgets import (
    BtcAnalysisCard,
    BuySellPressure,
    CardMeta,
    CreatorInfo,
    FlowPressureCard,
    FlowPressureEntry,
    IndicatorsCard,
    IndicatorValue,
    KeyLevel,
    LevelsCard,
    MarketMoodCard,
    MoodComponents,
    MoodData,
    MoodSignal,
    MoodTrend,
    NarrativePulseCard,
    NewsCard,
    OnchainEventCard,
    PortfolioAnalysisCard,
    PortfolioHolding,
    PriceLevel,
    QuickStatsCard,
    RebalanceSuggestion,
    Scenario,
    SectorMover,
    SetupCard,
    SupplyTier,
    TokenOnchainCard,
    WhaleTrackerCard,
    WhaleTransaction,
)

logger = get_logger(__name__)


class MCPOrchestrator:
    """Orchestrates MCP calls for all widget types.

    Initialises MCP server clients from environment variables.  Each
    widget method tries the real RateXAI service first and falls back to
    built-in demo data when the service is unreachable.
    """

    def __init__(self) -> None:
        endpoints = {
            "market": os.environ.get("MARKET_DATA_URL", ""),
            "onchain": os.environ.get("ONCHAIN_DATA_URL", ""),
            "social": os.environ.get("NEWS_DATA_URL", ""),
            "indicators": os.environ.get("MARKET_DATA_URL", ""),
            "trading": os.environ.get("FINANCIAL_LAYER_URL", ""),
        }
        self._servers = create_mcp_servers(endpoints)
        self._llm_research: LLMResearchProvider | None = None

    def attach_llm_research(self, provider: LLMResearchProvider) -> None:
        """Attach an LLM research provider for live-model data generation.

        When attached, widgets that fail to fetch from MCP will try the LLM
        before falling back to hardcoded demo data.
        """
        self._llm_research = provider
        logger.info(
            "LLM research provider attached",
            extra={"event": "llm_research_attached", "provider": provider.llm.name},
        )

    @property
    def has_llm_research(self) -> bool:
        return self._llm_research is not None and self._llm_research.is_available

    async def _ensure_price_context(self, asset: str, price_context: str = "") -> str:
        """Auto-fetch live price context from CoinGecko or Binance if not provided."""
        if price_context:
            return price_context
        live = await fetch_live_price(asset)
        if live and live.get("price"):
            return build_price_context(live)
        # Fallback to Binance ticker for price context
        ticker = await fetch_24h_ticker(asset)
        if ticker and ticker.get("lastPrice"):
            try:
                price = float(ticker["lastPrice"])
                change = float(ticker.get("priceChangePercent", 0))
                vol = float(ticker.get("quoteVolume", 0))
                return (
                    f"LIVE MARKET DATA (source: Binance):\n"
                    f"- {asset} current price: ${price:,.2f}\n"
                    f"- 24h change: {change:+.2f}%\n"
                    f"- 24h volume: ${vol:,.0f}\n"
                    f"\nCRITICAL: Use these EXACT values as anchors."
                )
            except (ValueError, TypeError):
                pass
        return ""

    async def _try_llm_widget(
        self,
        widget_type: str,
        asset: str,
        model_cls: type,
        extra_context: str = "",
    ):
        """Try to generate widget data via LLM research provider.

        Returns a validated model instance or None.
        """
        if not self.has_llm_research:
            return None
        from llm.research import WIDGET_SCHEMAS

        schema = WIDGET_SCHEMAS.get(widget_type)
        if not schema:
            return None
        data = await self._llm_research.generate_widget_data(
            widget_type,
            asset,
            schema,
            extra_context,
        )
        if not data:
            return None
        try:
            result = model_cls.model_validate(data)
            # Tag data source as LLM
            if hasattr(result, "meta") and hasattr(result.meta, "data_source"):
                result.meta.data_source = "llm"
            return result
        except Exception:
            logger.debug("LLM research data failed validation for %s/%s", widget_type, asset)
            return None

    async def generate_followup(self, question: str, asset: str, widget_context: str = "") -> str:
        """Generate a conversational follow-up via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_followup(question, asset, widget_context)

    async def generate_summary(self, widget_type: str, asset: str, widget_data: dict) -> str:
        """Generate a short summary via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_summary(widget_type, asset, widget_data)

    async def generate_process_update(
        self,
        request_kind: str,
        asset: str,
        current_stage: str,
        recent_stages: list[str] | None = None,
    ) -> str:
        """Generate a compact process update via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_process_update(
            request_kind=request_kind,
            asset=asset,
            current_stage=current_stage,
            recent_stages=recent_stages,
        )

    def _server(self, stype: MCPServerType) -> MCPServerClient:
        return self._servers[stype]

    async def get_market_mood(self, asset: str, price_context: str = "") -> MarketMoodCard:
        """Build a MARKET_MOOD card for the given asset."""
        # Try RateXAI social server first
        real = await self._server(MCPServerType.SOCIAL).call(
            "get_market_mood",
            {"asset": asset},
        )
        if real and isinstance(real, dict) and "mood" in real:
            try:
                card = MarketMoodCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real market mood for %s", asset)

        # 2. Try real Fear & Greed Index + Binance ticker
        fng, ticker_data = await asyncio.gather(
            fetch_fear_greed(),
            fetch_24h_ticker(asset),
            return_exceptions=True,
        )
        if isinstance(fng, Exception):
            fng = None
        if isinstance(ticker_data, Exception):
            ticker_data = None

        if fng and isinstance(fng, dict) and fng.get("value") is not None:
            score = fng["value"]
            label = fng.get("label", "Neutral")
            history = fng.get("history_7d", [])
            from_7d = history[-1] if len(history) >= 7 else score
            delta = score - from_7d

            # Build signals from Binance ticker
            fear_signals = []
            greed_signals = []
            change_pct = 0.0
            vol_24h = 0.0
            if ticker_data and isinstance(ticker_data, dict):
                try:
                    change_pct = float(ticker_data.get("priceChangePercent", 0))
                    vol_24h = float(ticker_data.get("quoteVolume", 0))
                except (ValueError, TypeError):
                    pass
                if change_pct < 0:
                    fear_signals.append(MoodSignal(indicator="Price decline", value=f"{change_pct:+.1f}% (24h)"))
                else:
                    greed_signals.append(MoodSignal(indicator="Price gain", value=f"{change_pct:+.1f}% (24h)"))
                greed_signals.append(MoodSignal(indicator="24h Volume", value=f"${vol_24h:,.0f}"))

            if score < 30:
                fear_signals.append(MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Extreme Fear"))
            elif score < 45:
                fear_signals.append(MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Fear"))
            elif score > 70:
                greed_signals.append(MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Extreme Greed"))
            elif score > 55:
                greed_signals.append(MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Greed"))

            # Compute RSI from OHLCV for mood components
            from mcp_bus.market_data import compute_rsi, fetch_ohlcv as _fetch_ohlcv
            ohlcv_data = await _fetch_ohlcv(asset, "1d", 30)
            rsi_daily = None
            if ohlcv_data:
                closes = [float(k[4]) for k in ohlcv_data]
                rsi_daily = compute_rsi(closes, 14)

            return MarketMoodCard(
                asset=asset,
                mood=MoodData(
                    score=score,
                    label=label,
                    emoji="worried_face" if score < 40 else ("slightly_smiling_face" if score > 60 else "neutral_face"),
                    trend_7d=MoodTrend(**{"from": from_7d, "to": score, "delta": delta}),
                ),
                signals={
                    "fear": fear_signals or [MoodSignal(indicator="Low sentiment", value="Market cautious")],
                    "greed": greed_signals or [MoodSignal(indicator="Market stable", value="No strong greed signals")],
                },
                components=MoodComponents(
                    social_sentiment=float(score),
                    funding_rate=0.0,
                    liquidations_24h=0,
                    rsi_daily=rsi_daily or 50.0,
                    dominance=None,
                ),
                meta=CardMeta(
                    source_count=2,
                    confidence=85,
                    updated_ago="live — Alternative.me / Binance",
                    data_source="binance",
                ),
            )

        # Auto-fetch live price context if not provided
        price_context = await self._ensure_price_context(asset, price_context)

        # Try LLM research
        llm_result = await self._try_llm_widget("MARKET_MOOD", asset, MarketMoodCard, price_context)
        if llm_result:
            return llm_result

        # Fallback: demo data
        moods = {
            "BTC": (45, "Cautious", "neutral_face"),
            "ETH": (35, "Fearful", "worried_face"),
            "SOL": (50, "Neutral", "neutral_face"),
            "BNB": (40, "Cautious", "neutral_face"),
        }
        score, label, emoji = moods.get(asset.upper(), (50, "Neutral", "neutral_face"))

        return MarketMoodCard(
            asset=asset,
            mood=MoodData(
                score=score,
                label=label,
                emoji=emoji,
                trend_7d=MoodTrend(**{"from": max(0, score - 7), "to": score, "delta": 7}),
            ),
            signals={
                "fear": [
                    MoodSignal(indicator="Liquidations", value="$965M (24h)"),
                    MoodSignal(indicator="Funding", value="Negative"),
                    MoodSignal(indicator="RSI", value="Oversold (28)"),
                ],
                "greed": [
                    MoodSignal(indicator="ETF AUM", value=">$100B"),
                    MoodSignal(indicator="Dominance", value="58%"),
                    MoodSignal(indicator="Mindshare", value="#1 on CT"),
                ],
            },
            components=MoodComponents(
                social_sentiment=42,
                funding_rate=-0.02,
                liquidations_24h=965_000_000,
                rsi_daily=28,
                dominance=58.0,
            ),
            meta=CardMeta(
                source_count=0, updated_ago="demo — no live data", confidence=30, data_source="demo"
            ),
        )

    async def get_whale_tracker(self, asset: str, price_context: str = "") -> WhaleTrackerCard:
        """Build a WHALE_TRACKER card."""
        # Try RateXAI onchain server first
        real = await self._server(MCPServerType.ONCHAIN).call(
            "get_whale_tracker",
            {"asset": asset},
        )
        if real and isinstance(real, dict) and "inflow_24h" in real:
            try:
                card = WhaleTrackerCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real whale data for %s", asset)

        # Auto-fetch live price context if not provided
        price_context = await self._ensure_price_context(asset, price_context)

        # Try LLM research
        llm_result = await self._try_llm_widget(
            "WHALE_TRACKER", asset, WhaleTrackerCard, price_context
        )
        if llm_result:
            return llm_result

        # Fallback: demo data
        whale_flows = {
            "BTC": {"inflow": 85_000_000, "outflow": -62_000_000, "net": 23_000_000},
            "ETH": {"inflow": 12_400_000, "outflow": -8_200_000, "net": 4_200_000},
            "SOL": {"inflow": 28_000_000, "outflow": -15_000_000, "net": 13_000_000},
            "BNB": {"inflow": 5_600_000, "outflow": -7_200_000, "net": -1_600_000},
            "ARB": {"inflow": 1_200_000, "outflow": -800_000, "net": 400_000},
        }
        flows = whale_flows.get(
            asset.upper(), {"inflow": 1_000_000, "outflow": -500_000, "net": 500_000}
        )

        whale_txs = {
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
        txs = whale_txs.get(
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
        # Try LLM research
        llm_result = await self._try_llm_widget("TOKEN_ONCHAIN", asset, TokenOnchainCard)
        if llm_result:
            return llm_result

        # Fallback: demo data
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

    async def get_narrative_pulse(self, narrative: str = "Market") -> NarrativePulseCard:
        """Build a NARRATIVE_PULSE card."""
        # Try LLM research
        llm_result = await self._try_llm_widget("NARRATIVE_PULSE", narrative, NarrativePulseCard)
        if llm_result:
            return llm_result

        # Fallback: demo data
        return NarrativePulseCard(
            narrative=narrative,
            catalyst="EU MiCA exemption for privacy coins speculation",
            catalyst_source="CoinDesk, The Block",
            catalyst_mentions=847,
            sector_movers=[
                SectorMover(symbol="XMR", change_pct=24, label="Leader"),
                SectorMover(symbol="ZEC", change_pct=18, label="Follow"),
                SectorMover(symbol="SCRT", change_pct=12, label="Lagging"),
                SectorMover(symbol="DASH", change_pct=8, label="Lagging"),
            ],
            pattern="XMR leads -> ZEC follows in 24-48h (82%)",
            insight="SCRT hasn't caught up yet. Historical lag: 3-5 days",
            suggested_play="SCRT Catch-up Play",
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_portfolio_analysis(self, user_id: str) -> PortfolioAnalysisCard:
        """Build a PORTFOLIO_ANALYSIS card."""
        # Try LLM research
        llm_result = await self._try_llm_widget(
            "PORTFOLIO_ANALYSIS",
            "PORTFOLIO",
            PortfolioAnalysisCard,
        )
        if llm_result:
            return llm_result

        # Fallback: demo data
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
                RebalanceSuggestion(
                    action="Reduce BTC by 5%",
                    reason="Add stables (hedge)",
                ),
                RebalanceSuggestion(
                    action="Reduce ETH by 3%",
                    reason="Add SOL (lower correlation)",
                ),
            ],
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_btc_analysis(self, asset: str = "BTC") -> BtcAnalysisCard:
        """Build a comprehensive analysis card for any asset."""
        # Auto-fetch live price context
        price_context = await self._ensure_price_context(asset)

        # Try LLM research
        llm_result = await self._try_llm_widget("BTC_ANALYSIS", asset, BtcAnalysisCard, price_context)
        if llm_result:
            return llm_result

        # Fallback: demo data
        # Approximate Q1 2025 prices
        asset_data = {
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

        d = asset_data.get(
            asset.upper(),
            {
                "price": 100,
                "sentiment": 5,
                "dominance": 1,
                "rsi": 50,
                "mood": 50,
                "mood_label": "Neutral",
                "levels": [
                    KeyLevel(price=105, label="R1", level_type="resistance"),
                    KeyLevel(price=100, label="Current", level_type="current"),
                    KeyLevel(price=95, label="S1", level_type="support"),
                ],
                "scenarios": [
                    Scenario(
                        name="Base",
                        probability_pct=60,
                        emoji="chart_with_upwards_trend",
                        description="Range-bound",
                    ),
                    Scenario(
                        name="Bear",
                        probability_pct=20,
                        emoji="chart_with_downwards_trend",
                        description="Breakdown risk",
                    ),
                    Scenario(
                        name="Bull",
                        probability_pct=20,
                        emoji="rocket",
                        description="Breakout potential",
                    ),
                ],
            },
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
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_quick_stats(self, asset: str) -> QuickStatsCard:
        """Build a QUICK_STATS card for the given asset.

        Fallback chain: MCP → CoinGecko live → LLM (with CoinGecko context) → demo.
        """
        # 1. Try RateXAI market server first
        real = await self._server(MCPServerType.MARKET).call(
            "get_quick_stats",
            {"asset": asset},
        )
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

        # 2. Try CoinGecko live data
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
                    source_count=1,
                    confidence=90,
                    updated_ago="live — CoinGecko",
                    data_source="mcp",
                ),
            )

        # 3. Try Binance 24h ticker as price source
        ticker = await fetch_24h_ticker(asset)
        if ticker and ticker.get("lastPrice"):
            try:
                price = float(ticker["lastPrice"])
                change_pct = float(ticker.get("priceChangePercent", 0))
                volume = float(ticker.get("quoteVolume", 0))
                return QuickStatsCard(
                    asset=asset,
                    price=price,
                    change_24h_pct=change_pct,
                    volume_24h=volume,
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

        # 4. Try LLM research
        llm_result = await self._try_llm_widget("QUICK_STATS", asset, QuickStatsCard)
        if llm_result:
            return llm_result

        # 5. Fallback: demo data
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
        # Try RateXAI market server first
        real = await self._server(MCPServerType.MARKET).call(
            "get_flow_pressure",
            {"asset": asset},
        )
        if real and isinstance(real, dict) and "overall_bias" in real:
            try:
                card = FlowPressureCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real flow pressure for %s", asset)

        # 2. Try real Binance ticker → compute flow pressure
        ticker = await fetch_24h_ticker(asset)
        if ticker:
            flow = compute_flow_from_ticker(ticker)
            if flow:
                try:
                    vol = flow["volume_24h"]
                    bp = flow["buy_pct_24h"]
                    sp = flow["sell_pct_24h"]
                    # Build multi-timeframe approximations from 24h data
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
                    # Estimate large order counts from trade count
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

        # Auto-fetch live price context if not provided
        price_context = await self._ensure_price_context(asset, price_context)

        # Try LLM research
        llm_result = await self._try_llm_widget(
            "FLOW_PRESSURE", asset, FlowPressureCard, price_context
        )
        if llm_result:
            return llm_result

        # Fallback: demo data
        flow_data = {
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
        d = flow_data.get(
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

    async def get_levels(self, asset: str, price_context: str = "") -> LevelsCard:
        """Build a LEVELS card with key support/resistance."""
        # Try RateXAI market server first
        real = await self._server(MCPServerType.MARKET).call(
            "get_levels",
            {"asset": asset},
        )
        if real and isinstance(real, dict) and "levels" in real:
            try:
                card = LevelsCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real levels for %s", asset)

        # 2. Try real Binance OHLCV → compute levels
        ohlcv = await fetch_ohlcv(asset, "1h", 200)
        if ohlcv:
            current_price = float(ohlcv[-1][4])
            level_data = compute_levels_from_ohlcv(ohlcv, current_price)
            if level_data:
                try:
                    level_objects = [PriceLevel(**lv) for lv in level_data["levels"]]
                    return LevelsCard(
                        asset=asset,
                        current_price=level_data["current_price"],
                        levels=level_objects,
                        nearest_support=level_data["nearest_support"],
                        nearest_resistance=level_data["nearest_resistance"],
                        range_pct=level_data["range_pct"],
                        meta=CardMeta(
                            source_count=1,
                            confidence=90,
                            updated_ago="live — Binance",
                            data_source="binance",
                        ),
                    )
                except Exception:
                    logger.debug("Failed to build levels from Binance for %s", asset)

        # Auto-fetch live price context if not provided
        price_context = await self._ensure_price_context(asset, price_context)

        # Try LLM research
        llm_result = await self._try_llm_widget("LEVELS", asset, LevelsCard, price_context)
        if llm_result:
            return llm_result

        # Fallback: demo data (approximate Q1 2025 prices)
        prices = {"BTC": 86_500, "ETH": 2_100, "SOL": 128, "BNB": 595}
        price = prices.get(asset.upper(), 100)

        if asset.upper() == "BTC":
            levels = [
                PriceLevel(
                    price=95_000,
                    label="R3",
                    level_type="resistance",
                    strength="strong",
                    touches=3,
                    source="fibo",
                ),
                PriceLevel(
                    price=91_000,
                    label="R2",
                    level_type="resistance",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
                PriceLevel(
                    price=88_500,
                    label="R1",
                    level_type="resistance",
                    strength="medium",
                    touches=5,
                    source="structure",
                ),
                PriceLevel(
                    price=84_000,
                    label="S1",
                    level_type="support",
                    strength="medium",
                    touches=4,
                    source="pivot",
                ),
                PriceLevel(
                    price=80_000,
                    label="S2",
                    level_type="support",
                    strength="strong",
                    touches=3,
                    source="structure",
                ),
                PriceLevel(
                    price=74_000,
                    label="S3",
                    level_type="support",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
            ]
            nearest_s, nearest_r = 84_000, 88_500
        elif asset.upper() == "ETH":
            levels = [
                PriceLevel(
                    price=2_400,
                    label="R2",
                    level_type="resistance",
                    strength="strong",
                    touches=3,
                    source="structure",
                ),
                PriceLevel(
                    price=2_250,
                    label="R1",
                    level_type="resistance",
                    strength="medium",
                    touches=4,
                    source="structure",
                ),
                PriceLevel(
                    price=1_980,
                    label="S1",
                    level_type="support",
                    strength="strong",
                    touches=5,
                    source="structure",
                ),
                PriceLevel(
                    price=1_850,
                    label="S2",
                    level_type="support",
                    strength="medium",
                    touches=2,
                    source="fibo",
                ),
            ]
            nearest_s, nearest_r = 1_980, 2_250
        elif asset.upper() == "SOL":
            levels = [
                PriceLevel(
                    price=155,
                    label="R3",
                    level_type="resistance",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
                PriceLevel(
                    price=142,
                    label="R2",
                    level_type="resistance",
                    strength="medium",
                    touches=3,
                    source="fibo",
                ),
                PriceLevel(
                    price=135,
                    label="R1",
                    level_type="resistance",
                    strength="medium",
                    touches=4,
                    source="structure",
                ),
                PriceLevel(
                    price=118,
                    label="S1",
                    level_type="support",
                    strength="medium",
                    touches=3,
                    source="pivot",
                ),
                PriceLevel(
                    price=110,
                    label="S2",
                    level_type="support",
                    strength="strong",
                    touches=5,
                    source="structure",
                ),
                PriceLevel(
                    price=95,
                    label="S3",
                    level_type="support",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
            ]
            nearest_s, nearest_r = 118, 135
        elif asset.upper() == "BNB":
            levels = [
                PriceLevel(
                    price=680,
                    label="R3",
                    level_type="resistance",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
                PriceLevel(
                    price=640,
                    label="R2",
                    level_type="resistance",
                    strength="medium",
                    touches=3,
                    source="fibo",
                ),
                PriceLevel(
                    price=620,
                    label="R1",
                    level_type="resistance",
                    strength="medium",
                    touches=4,
                    source="structure",
                ),
                PriceLevel(
                    price=570,
                    label="S1",
                    level_type="support",
                    strength="medium",
                    touches=3,
                    source="pivot",
                ),
                PriceLevel(
                    price=550,
                    label="S2",
                    level_type="support",
                    strength="strong",
                    touches=4,
                    source="structure",
                ),
                PriceLevel(
                    price=520,
                    label="S3",
                    level_type="support",
                    strength="strong",
                    touches=2,
                    source="structure",
                ),
            ]
            nearest_s, nearest_r = 570, 620
        else:
            levels = [
                PriceLevel(
                    price=price * 1.05, label="R1", level_type="resistance", strength="medium"
                ),
                PriceLevel(price=price * 0.95, label="S1", level_type="support", strength="medium"),
            ]
            nearest_s, nearest_r = price * 0.95, price * 1.05

        range_pct = ((nearest_r - nearest_s) / price) * 100 if price > 0 else 0

        return LevelsCard(
            asset=asset,
            current_price=price,
            levels=levels,
            nearest_support=nearest_s,
            nearest_resistance=nearest_r,
            range_pct=round(range_pct, 1),
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_indicators(
        self, asset: str, timeframe: str = "1h", price_context: str = ""
    ) -> IndicatorsCard:
        """Build an INDICATORS card with technical summary."""
        # Try RateXAI indicators server first
        real = await self._server(MCPServerType.INDICATORS).call(
            "get_indicators",
            {"asset": asset, "timeframe": timeframe},
        )
        if real and isinstance(real, dict) and "overall_signal" in real:
            try:
                card = IndicatorsCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real indicators for %s", asset)

        # 2. Try real Binance OHLCV → compute indicators
        ohlcv = await fetch_ohlcv(asset, "1h", 200)
        if ohlcv:
            computed = compute_all_indicators(ohlcv)
            if computed:
                try:
                    ind_objects = [
                        IndicatorValue(**ind) for ind in computed["indicators"]
                    ]
                    return IndicatorsCard(
                        asset=asset,
                        timeframe=timeframe,
                        overall_signal=computed["overall_signal"],
                        buy_count=computed["buy_count"],
                        sell_count=computed["sell_count"],
                        neutral_count=computed["neutral_count"],
                        indicators=ind_objects,
                        meta=CardMeta(
                            source_count=1,
                            confidence=92,
                            updated_ago="live — Binance",
                            data_source="binance",
                        ),
                    )
                except Exception:
                    logger.debug("Failed to build indicators from Binance for %s", asset)

        # Auto-fetch live price context if not provided
        price_context = await self._ensure_price_context(asset, price_context)

        # Try LLM research
        llm_result = await self._try_llm_widget("INDICATORS", asset, IndicatorsCard, price_context)
        if llm_result:
            return llm_result

        # Fallback: demo data
        indicator_sets = {
            "BTC": {
                "overall": "neutral",
                "buy": 4,
                "sell": 5,
                "neutral": 3,
                "rsi": "45.7",
                "macd": "Bearish divergence",
                "ema20": "Below",
                "ema50": "Below",
                "ema200": "Above",
                "stoch": "38",
                "bb": "Contracting",
                "adx": "22",
                "obv": "Declining",
                "vwap": "Above price",
                "atr": "$1,800",
                "cci": "-32",
            },
            "ETH": {
                "overall": "buy",
                "buy": 7,
                "sell": 3,
                "neutral": 2,
                "rsi": "58.3",
                "macd": "Bullish cross",
                "ema20": "Above",
                "ema50": "Above",
                "ema200": "Above",
                "stoch": "72",
                "bb": "Expanding",
                "adx": "28",
                "obv": "Rising",
                "vwap": "Below price",
                "atr": "$85",
                "cci": "+45",
            },
            "SOL": {
                "overall": "strong_buy",
                "buy": 8,
                "sell": 2,
                "neutral": 2,
                "rsi": "62.1",
                "macd": "Bullish momentum",
                "ema20": "Above",
                "ema50": "Above",
                "ema200": "Above",
                "stoch": "68",
                "bb": "Expanding",
                "adx": "32",
                "obv": "Rising strongly",
                "vwap": "Below price",
                "atr": "$8.5",
                "cci": "+78",
            },
            "BNB": {
                "overall": "neutral",
                "buy": 4,
                "sell": 4,
                "neutral": 4,
                "rsi": "45.1",
                "macd": "Neutral",
                "ema20": "At price",
                "ema50": "Below",
                "ema200": "Above",
                "stoch": "42",
                "bb": "Flat",
                "adx": "18",
                "obv": "Flat",
                "vwap": "At price",
                "atr": "$15",
                "cci": "-8",
            },
        }
        s = indicator_sets.get(
            asset.upper(),
            {
                "overall": "neutral",
                "buy": 4,
                "sell": 4,
                "neutral": 4,
                "rsi": "50.0",
                "macd": "Neutral",
                "ema20": "At price",
                "ema50": "At price",
                "ema200": "Below",
                "stoch": "50",
                "bb": "Flat",
                "adx": "15",
                "obv": "Flat",
                "vwap": "At price",
                "atr": "$5",
                "cci": "0",
            },
        )

        sig_map = {
            "Above": "bullish",
            "Below": "bearish",
            "At price": "neutral",
            "Rising": "bullish",
            "Rising strongly": "bullish",
            "Declining": "bearish",
            "Flat": "neutral",
            "Expanding": "bullish",
            "Contracting": "bearish",
        }

        def _sig(val: str) -> str:
            return sig_map.get(val, "neutral")

        return IndicatorsCard(
            asset=asset,
            timeframe=timeframe,
            overall_signal=s["overall"],
            buy_count=s["buy"],
            sell_count=s["sell"],
            neutral_count=s["neutral"],
            indicators=[
                IndicatorValue(
                    name="RSI(14)",
                    value=s["rsi"],
                    signal="neutral"
                    if 40 <= float(s["rsi"]) <= 60
                    else ("bullish" if float(s["rsi"]) > 60 else "bearish"),
                    timeframe=timeframe,
                ),
                IndicatorValue(
                    name="MACD",
                    value=s["macd"],
                    signal="bullish"
                    if "Bullish" in s["macd"]
                    else ("bearish" if "Bearish" in s["macd"] else "neutral"),
                    timeframe=timeframe,
                ),
                IndicatorValue(
                    name="EMA(20)", value=s["ema20"], signal=_sig(s["ema20"]), timeframe=timeframe
                ),
                IndicatorValue(
                    name="EMA(50)", value=s["ema50"], signal=_sig(s["ema50"]), timeframe=timeframe
                ),
                IndicatorValue(
                    name="EMA(200)",
                    value=s["ema200"],
                    signal=_sig(s["ema200"]),
                    timeframe=timeframe,
                ),
                IndicatorValue(
                    name="Stoch RSI", value=s["stoch"], signal="neutral", timeframe=timeframe
                ),
                IndicatorValue(
                    name="BB Width", value=s["bb"], signal=_sig(s["bb"]), timeframe=timeframe
                ),
                IndicatorValue(
                    name="ADX",
                    value=s["adx"],
                    signal="bullish" if int(s["adx"]) > 25 else "neutral",
                    timeframe=timeframe,
                ),
                IndicatorValue(
                    name="OBV", value=s["obv"], signal=_sig(s["obv"]), timeframe=timeframe
                ),
                IndicatorValue(
                    name="VWAP",
                    value=s["vwap"],
                    signal="bullish"
                    if s["vwap"] == "Below price"
                    else ("bearish" if s["vwap"] == "Above price" else "neutral"),
                    timeframe=timeframe,
                ),
                IndicatorValue(
                    name="ATR(14)", value=s["atr"], signal="neutral", timeframe=timeframe
                ),
                IndicatorValue(
                    name="CCI",
                    value=s["cci"],
                    signal="bearish"
                    if s["cci"].startswith("-")
                    else ("bullish" if s["cci"].startswith("+") else "neutral"),
                    timeframe=timeframe,
                ),
            ],
            meta=CardMeta(confidence=25, updated_ago="demo — no live data", data_source="demo"),
        )

    async def get_auto_widgets(self, asset: str) -> dict:
        """V7.0 core flow: fetch all dashboard widgets for a token.

        Phase 0: CoinGecko live price fetch (for both QUICK_STATS and LLM context).
        Phase 1: Build QUICK_STATS from live data.
        Phase 2: Remaining widgets in parallel anchored to live price.
        """
        # Phase 0: fetch live price from CoinGecko (shared across all widgets)
        live_data = await fetch_live_price(asset)

        # Phase 1: QUICK_STATS — use live data directly if available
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
                    source_count=1,
                    confidence=90,
                    updated_ago="live — CoinGecko",
                    data_source="mcp",
                ),
            )
            price_context = build_price_context(live_data)
        else:
            # Fallback: use get_quick_stats (MCP → LLM → demo)
            quick_stats = await self.get_quick_stats(asset)
            price_context = (
                f"Current {asset} price: ${quick_stats.price:,.2f}, "
                f"24h change: {quick_stats.change_24h_pct:+.1f}%, "
                f"market cap: ${quick_stats.market_cap:,.0f}. "
                f"Use this price as the anchor for all levels, flows, and analysis."
            )

        # Phase 2: remaining widgets in parallel with live price context
        flow, mood, levels, indicators, whales = await asyncio.gather(
            self.get_flow_pressure(asset, price_context=price_context),
            self.get_market_mood(asset, price_context=price_context),
            self.get_levels(asset, price_context=price_context),
            self.get_indicators(asset, price_context=price_context),
            self.get_whale_tracker(asset, price_context=price_context),
        )

        return {
            "QUICK_STATS": quick_stats,
            "FLOW_PRESSURE": flow,
            "MARKET_MOOD": mood,
            "LEVELS": levels,
            "INDICATORS": indicators,
            "WHALE_ACTIVITY": whales,
        }

    async def get_global_feed(self) -> list[dict]:
        """Build the global feed items for the chat panel."""
        # Try LLM research for feed
        if self.has_llm_research:
            feed_schema = (
                '[{"type": "ONCHAIN_EVENT|NEWS|SETUP", '
                '"age": "string", "content": {..}}]\n'
                "ONCHAIN_EVENT content: "
                '{"description": str, "amount_usd": float, '
                '"context": str, "asset": str}\n'
                "NEWS content: "
                '{"headline": str, "impact": "low|medium|high", '
                '"assets": [str], "source": str}\n'
                "SETUP content: "
                '{"asset": str, "side": "BUY|SELL", '
                '"thesis_short": str, "entry_price": float, '
                '"sl_pct": float, "tp_pct": float, '
                '"confidence": int}'
            )
            data = await self._llm_research.generate_widget_data(
                "GLOBAL_FEED",
                "MARKET",
                feed_schema,
                "Generate 3-5 realistic feed items: mix of on-chain events, news, and setup ideas. "
                "Use real protocol names and plausible data.",
            )
            if data and isinstance(data, list):
                feed_items = []
                for item in data:
                    item_type = item.get("type", "")
                    content = item.get("content", {})
                    age = item.get("age", "just now")
                    if item_type == "ONCHAIN_EVENT":
                        feed_items.append(
                            {
                                "type": "ONCHAIN_EVENT",
                                "age": age,
                                "content": OnchainEventCard(**content),
                            }
                        )
                    elif item_type == "NEWS":
                        feed_items.append(
                            {
                                "type": "NEWS",
                                "age": age,
                                "content": NewsCard(**content),
                            }
                        )
                    elif item_type == "SETUP":
                        feed_items.append(
                            {
                                "type": "SETUP",
                                "age": age,
                                "content": SetupCard(**content),
                            }
                        )
                if feed_items:
                    return feed_items

        # Fallback: demo data
        return [
            {
                "type": "ONCHAIN_EVENT",
                "age": "demo",
                "content": OnchainEventCard(
                    description="$45M moved to Hyperliquid",
                    amount_usd=45_000_000,
                    context="Same wallets that called PENDLE bottom",
                    asset="MULTI",
                ),
            },
            {
                "type": "NEWS",
                "age": "demo",
                "content": NewsCard(
                    headline="Fed holds rates steady",
                    impact="medium",
                    assets=["BTC", "ETH", "SPX"],
                    source="Reuters",
                ),
            },
            {
                "type": "SETUP",
                "age": "demo",
                "content": SetupCard(
                    asset="BTC",
                    side="BUY",
                    thesis_short="Breakout + Pressure up",
                    entry_price=86_500,
                    sl_pct=5,
                    tp_pct=5.8,
                    confidence=78,
                ),
            },
        ]
