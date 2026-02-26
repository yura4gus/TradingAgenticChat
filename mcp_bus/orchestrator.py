"""MCP Orchestrator — single context bus for all widget data.

Aggregates data from all providers and builds typed card objects.
In production: parallel async calls to MCP endpoints.
Stub implementation returns realistic demo data.
"""

from __future__ import annotations

from models.widgets import (
    BtcAnalysisCard,
    CardMeta,
    CreatorInfo,
    BuySellPressure,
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


class MCPOrchestrator:
    """Orchestrates MCP calls for all widget types."""

    async def get_market_mood(self, asset: str) -> MarketMoodCard:
        """Build a MARKET_MOOD card for the given asset."""
        # Demo data — in production: parallel fetches from sentiment/funding/liquidation APIs
        moods = {
            "BTC": (45, "Cautious", "neutral_face"),
            "ETH": (62, "Optimistic", "slightly_smiling_face"),
            "SOL": (68, "Optimistic", "slightly_smiling_face"),
            "BNB": (40, "Fear", "worried_face"),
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
            meta=CardMeta(source_count=12, updated_ago="2m ago", confidence=72),
        )

    async def get_whale_tracker(self, asset: str) -> WhaleTrackerCard:
        """Build a WHALE_TRACKER card."""
        return WhaleTrackerCard(
            asset=asset,
            supply_distribution=[
                SupplyTier(label="Whales", emoji="whale", range_label=">1M", pct=68.2),
                SupplyTier(label="Sharks", emoji="shark", range_label="100K-1M", pct=15.4),
                SupplyTier(label="Fish", emoji="fish", range_label="10K-100K", pct=11.2),
                SupplyTier(label="Shrimp", emoji="shrimp", range_label="<10K", pct=5.2),
            ],
            inflow_24h=12_400_000,
            outflow_24h=-8_200_000,
            net_flow_24h=4_200_000,
            notable_txs=[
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
            meta=CardMeta(confidence=85, updated_ago="5m ago"),
        )

    async def get_token_onchain(self, asset: str) -> TokenOnchainCard:
        """Build a TOKEN_ONCHAIN card for small/new cap tokens."""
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
            meta=CardMeta(confidence=75, updated_ago="10m ago"),
        )

    async def get_narrative_pulse(self, narrative: str = "Market") -> NarrativePulseCard:
        """Build a NARRATIVE_PULSE card."""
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
            meta=CardMeta(confidence=68, updated_ago="1h ago"),
        )

    async def get_portfolio_analysis(self, user_id: str) -> PortfolioAnalysisCard:
        """Build a PORTFOLIO_ANALYSIS card."""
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
            meta=CardMeta(confidence=80, updated_ago="just now"),
        )

    async def get_btc_analysis(self) -> BtcAnalysisCard:
        """Build a comprehensive BTC_ANALYSIS card."""
        return BtcAnalysisCard(
            asset="BTC",
            current_price=68_000,
            sentiment_score=4.5,
            dominance_pct=58,
            rsi_daily=15.7,
            mood_score=45,
            mood_label="Cautious",
            key_levels=[
                KeyLevel(price=80_107, label="Fibo 50% (major)", level_type="resistance"),
                KeyLevel(price=75_917, label="Fibo 61.8%", level_type="resistance"),
                KeyLevel(price=70_000, label="Psychological", level_type="resistance"),
                KeyLevel(price=68_000, label="Current price", level_type="current"),
                KeyLevel(price=66_072, label="Daily pivot", level_type="support"),
                KeyLevel(price=61_500, label="Recent low cluster", level_type="support"),
                KeyLevel(price=52_500, label="Channel bottom (extreme)", level_type="support"),
            ],
            scenarios=[
                Scenario(
                    name="Base", probability_pct=60, emoji="chart_with_upwards_trend",
                    description="Range $60-72K, volatile",
                ),
                Scenario(
                    name="Bear", probability_pct=25, emoji="chart_with_downwards_trend",
                    description="Break $60K -> $50-55K target",
                ),
                Scenario(
                    name="Bull", probability_pct=15, emoji="rocket",
                    description="Bounce -> $76-80K test",
                ),
            ],
            meta=CardMeta(confidence=65, updated_ago="15m ago"),
        )

    async def get_quick_stats(self, asset: str) -> QuickStatsCard:
        """Build a QUICK_STATS card for the given asset."""
        stats = {
            "BTC": {"price": 68_000, "change": 2.4, "vol": 32_500_000_000, "mc": 1_340_000_000_000,
                     "ath": 73_750, "ath_chg": -7.8, "rank": 1, "supply": 19_600_000, "fdv": 1_428_000_000_000},
            "ETH": {"price": 3_250, "change": 1.8, "vol": 15_200_000_000, "mc": 390_000_000_000,
                     "ath": 4_878, "ath_chg": -33.4, "rank": 2, "supply": 120_200_000, "fdv": 390_000_000_000},
            "SOL": {"price": 142, "change": 5.2, "vol": 3_800_000_000, "mc": 62_000_000_000,
                     "ath": 260, "ath_chg": -45.4, "rank": 5, "supply": 436_000_000, "fdv": 82_000_000_000},
        }
        s = stats.get(asset.upper(), {
            "price": 100, "change": 0, "vol": 1_000_000, "mc": 100_000_000,
            "ath": 200, "ath_chg": -50, "rank": 100, "supply": 1_000_000, "fdv": 200_000_000,
        })

        return QuickStatsCard(
            asset=asset,
            price=s["price"],
            change_24h_pct=s["change"],
            volume_24h=s["vol"],
            market_cap=s["mc"],
            ath=s["ath"],
            ath_change_pct=s["ath_chg"],
            rank=s["rank"],
            circulating_supply=s["supply"],
            fdv=s["fdv"],
            meta=CardMeta(confidence=95, updated_ago="live"),
        )

    async def get_flow_pressure(self, asset: str) -> FlowPressureCard:
        """Build a FLOW_PRESSURE card."""
        return FlowPressureCard(
            asset=asset,
            overall_bias="bullish",
            bias_strength=65,
            flows=[
                FlowPressureEntry(timeframe="5m", buy_volume=2_400_000, sell_volume=1_800_000,
                                  net_flow=600_000, buy_pct=57, sell_pct=43),
                FlowPressureEntry(timeframe="1h", buy_volume=18_000_000, sell_volume=14_500_000,
                                  net_flow=3_500_000, buy_pct=55, sell_pct=45),
                FlowPressureEntry(timeframe="4h", buy_volume=65_000_000, sell_volume=52_000_000,
                                  net_flow=13_000_000, buy_pct=56, sell_pct=44),
                FlowPressureEntry(timeframe="24h", buy_volume=320_000_000, sell_volume=280_000_000,
                                  net_flow=40_000_000, buy_pct=53, sell_pct=47),
            ],
            large_orders_buy=47,
            large_orders_sell=31,
            meta=CardMeta(confidence=78, updated_ago="live"),
        )

    async def get_levels(self, asset: str) -> LevelsCard:
        """Build a LEVELS card with key support/resistance."""
        prices = {"BTC": 68_000, "ETH": 3_250, "SOL": 142}
        price = prices.get(asset.upper(), 100)

        if asset.upper() == "BTC":
            levels = [
                PriceLevel(price=80_107, label="R3", level_type="resistance", strength="strong",
                           touches=3, source="fibo"),
                PriceLevel(price=75_917, label="R2", level_type="resistance", strength="strong",
                           touches=2, source="fibo"),
                PriceLevel(price=70_000, label="R1", level_type="resistance", strength="medium",
                           touches=5, source="structure"),
                PriceLevel(price=66_072, label="S1", level_type="support", strength="medium",
                           touches=4, source="pivot"),
                PriceLevel(price=61_500, label="S2", level_type="support", strength="strong",
                           touches=3, source="structure"),
                PriceLevel(price=52_500, label="S3", level_type="support", strength="strong",
                           touches=2, source="structure"),
            ]
            nearest_s, nearest_r = 66_072, 70_000
        elif asset.upper() == "ETH":
            levels = [
                PriceLevel(price=3_600, label="R2", level_type="resistance", strength="strong",
                           touches=3, source="structure"),
                PriceLevel(price=3_400, label="R1", level_type="resistance", strength="medium",
                           touches=4, source="structure"),
                PriceLevel(price=3_100, label="S1", level_type="support", strength="strong",
                           touches=5, source="structure"),
                PriceLevel(price=2_950, label="S2", level_type="support", strength="medium",
                           touches=2, source="fibo"),
            ]
            nearest_s, nearest_r = 3_100, 3_400
        else:
            levels = [
                PriceLevel(price=price * 1.05, label="R1", level_type="resistance", strength="medium"),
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
            meta=CardMeta(confidence=82, updated_ago="2m ago"),
        )

    async def get_indicators(self, asset: str, timeframe: str = "1h") -> IndicatorsCard:
        """Build an INDICATORS card with technical summary."""
        return IndicatorsCard(
            asset=asset,
            timeframe=timeframe,
            overall_signal="buy",
            buy_count=7,
            sell_count=3,
            neutral_count=2,
            indicators=[
                IndicatorValue(name="RSI(14)", value="58.3", signal="neutral", timeframe=timeframe),
                IndicatorValue(name="MACD", value="Bullish cross", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="EMA(20)", value="Above", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="EMA(50)", value="Above", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="EMA(200)", value="Above", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="Stoch RSI", value="72", signal="neutral", timeframe=timeframe),
                IndicatorValue(name="BB Width", value="Expanding", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="ADX", value="28", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="OBV", value="Rising", signal="bullish", timeframe=timeframe),
                IndicatorValue(name="VWAP", value="Below price", signal="bearish", timeframe=timeframe),
                IndicatorValue(name="ATR(14)", value="$85", signal="neutral", timeframe=timeframe),
                IndicatorValue(name="CCI", value="+45", signal="bearish", timeframe=timeframe),
            ],
            meta=CardMeta(confidence=75, updated_ago="live"),
        )

    async def get_auto_widgets(self, asset: str) -> dict:
        """V7.0 core flow: fetch all dashboard widgets for a token in parallel.

        Returns dict of widget_type -> card for the auto-widget dashboard.
        In production these are parallel async MCP calls.
        """
        quick_stats = await self.get_quick_stats(asset)
        flow = await self.get_flow_pressure(asset)
        mood = await self.get_market_mood(asset)
        levels = await self.get_levels(asset)
        indicators = await self.get_indicators(asset)
        whales = await self.get_whale_tracker(asset)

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
        return [
            {
                "type": "ONCHAIN_EVENT",
                "age": "2m ago",
                "content": OnchainEventCard(
                    description="$45M moved to Hyperliquid",
                    amount_usd=45_000_000,
                    context="Same wallets that called PENDLE bottom",
                    asset="MULTI",
                ),
            },
            {
                "type": "NEWS",
                "age": "15m ago",
                "content": NewsCard(
                    headline="Fed holds rates steady",
                    impact="medium",
                    assets=["BTC", "ETH", "SPX"],
                    source="Reuters",
                ),
            },
            {
                "type": "SETUP",
                "age": "1h ago",
                "content": SetupCard(
                    asset="BTC",
                    side="BUY",
                    thesis_short="Breakout + Pressure up",
                    entry_price=100_200,
                    sl_pct=5,
                    tp_pct=5.8,
                    confidence=78,
                ),
            },
        ]
