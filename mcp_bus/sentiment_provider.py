"""Sentiment & news data provider — market mood, narrative pulse, global feed."""

from __future__ import annotations

import asyncio

from integrations.mcp_servers import MCPServerType
from logging_config import get_logger
from mcp_bus._base_provider import BaseProvider
from mcp_bus.market_data import fetch_24h_ticker, fetch_fear_greed, fetch_ohlcv
from models.widgets import (
    CardMeta,
    MarketMoodCard,
    MoodComponents,
    MoodData,
    MoodSignal,
    MoodTrend,
    NarrativePulseCard,
    NewsCard,
    OnchainEventCard,
    SectorMover,
    SetupCard,
)

logger = get_logger(__name__)


class SentimentProvider(BaseProvider):
    """Market mood, narrative pulse, and global feed data."""

    async def get_market_mood(self, asset: str, price_context: str = "") -> MarketMoodCard:
        """Build a MARKET_MOOD card for the given asset."""
        # 1. RateXAI social server
        real = await self._server(MCPServerType.SOCIAL).call("get_market_mood", {"asset": asset})
        if real and isinstance(real, dict) and "mood" in real:
            try:
                card = MarketMoodCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real market mood for %s", asset)

        # 2. Fear & Greed Index + Binance ticker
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

            fear_signals: list[MoodSignal] = []
            greed_signals: list[MoodSignal] = []
            change_pct = 0.0
            if ticker_data and isinstance(ticker_data, dict):
                try:
                    change_pct = float(ticker_data.get("priceChangePercent", 0))
                    vol_24h = float(ticker_data.get("quoteVolume", 0))
                except (ValueError, TypeError):
                    change_pct = 0.0
                    vol_24h = 0.0
                if change_pct < 0:
                    fear_signals.append(
                        MoodSignal(indicator="Price decline", value=f"{change_pct:+.1f}% (24h)")
                    )
                else:
                    greed_signals.append(
                        MoodSignal(indicator="Price gain", value=f"{change_pct:+.1f}% (24h)")
                    )
                greed_signals.append(MoodSignal(indicator="24h Volume", value=f"${vol_24h:,.0f}"))

            if score < 30:
                fear_signals.append(
                    MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Extreme Fear")
                )
            elif score < 45:
                fear_signals.append(
                    MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Fear")
                )
            elif score > 70:
                greed_signals.append(
                    MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Extreme Greed")
                )
            elif score > 55:
                greed_signals.append(
                    MoodSignal(indicator="Fear & Greed Index", value=f"{score} — Greed")
                )

            from mcp_bus.market_data import compute_rsi

            ohlcv_data = await fetch_ohlcv(asset, "1d", 30)
            rsi_daily = None
            if ohlcv_data:
                closes = [float(k[4]) for k in ohlcv_data]
                rsi_daily = compute_rsi(closes, 14)

            return MarketMoodCard(
                asset=asset,
                mood=MoodData(
                    score=score,
                    label=label,
                    emoji="worried_face"
                    if score < 40
                    else ("slightly_smiling_face" if score > 60 else "neutral_face"),
                    trend_7d=MoodTrend(**{"from": from_7d, "to": score, "delta": delta}),
                ),
                signals={
                    "fear": fear_signals
                    or [MoodSignal(indicator="Low sentiment", value="Market cautious")],
                    "greed": greed_signals
                    or [MoodSignal(indicator="Market stable", value="No strong greed signals")],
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

        # 3. LLM research
        price_context = await self._ensure_price_context(asset, price_context)
        llm_result = await self._try_llm_widget("MARKET_MOOD", asset, MarketMoodCard, price_context)
        if llm_result:
            return llm_result

        # 4. Demo
        return self._demo_market_mood(asset)

    def _demo_market_mood(self, asset: str) -> MarketMoodCard:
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

    async def get_narrative_pulse(self, narrative: str = "Market") -> NarrativePulseCard:
        """Build a NARRATIVE_PULSE card."""
        llm_result = await self._try_llm_widget("NARRATIVE_PULSE", narrative, NarrativePulseCard)
        if llm_result:
            return llm_result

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

    async def get_global_feed(self) -> list[dict]:
        """Build the global feed items for the chat panel."""
        if self.has_llm_research:
            feed_schema = (
                '[{"type": "ONCHAIN_EVENT|NEWS|SETUP", '
                '"age": "string", "content": {..}}]\n'
                "ONCHAIN_EVENT content: "
                '{"description": str, "amount_usd": float, "context": str, "asset": str}\n'
                "NEWS content: "
                '{"headline": str, "impact": "low|medium|high", "assets": [str], "source": str}\n'
                "SETUP content: "
                '{"asset": str, "side": "BUY|SELL", "thesis_short": str, '
                '"entry_price": float, "sl_pct": float, "tp_pct": float, "confidence": int}'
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
                            {"type": "NEWS", "age": age, "content": NewsCard(**content)}
                        )
                    elif item_type == "SETUP":
                        feed_items.append(
                            {"type": "SETUP", "age": age, "content": SetupCard(**content)}
                        )
                if feed_items:
                    return feed_items

        # Demo fallback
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
