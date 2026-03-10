"""Technical analysis data provider — levels & indicators."""

from __future__ import annotations

from integrations.mcp_servers import MCPServerType
from logging_config import get_logger
from mcp_bus._base_provider import BaseProvider
from mcp_bus.market_data import compute_all_indicators, compute_levels_from_ohlcv, fetch_ohlcv
from models.widgets import (
    CardMeta,
    IndicatorsCard,
    IndicatorValue,
    LevelsCard,
    PriceLevel,
)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Demo fallback data
# ---------------------------------------------------------------------------

_DEMO_LEVELS: dict[str, dict] = {
    "BTC": {
        "price": 86_500,
        "levels": [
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
        ],
        "nearest_s": 84_000,
        "nearest_r": 88_500,
    },
    "ETH": {
        "price": 2_100,
        "levels": [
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
        ],
        "nearest_s": 1_980,
        "nearest_r": 2_250,
    },
    "SOL": {
        "price": 128,
        "levels": [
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
        ],
        "nearest_s": 118,
        "nearest_r": 135,
    },
    "BNB": {
        "price": 595,
        "levels": [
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
        ],
        "nearest_s": 570,
        "nearest_r": 620,
    },
}

_DEMO_INDICATORS: dict[str, dict] = {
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

_DEFAULT_INDICATORS = {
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
}

_SIG_MAP = {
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
    return _SIG_MAP.get(val, "neutral")


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class TechnicalProvider(BaseProvider):
    """Levels & indicator data via MCP → Binance → LLM → demo."""

    async def get_levels(self, asset: str, price_context: str = "") -> LevelsCard:
        """Build a LEVELS card with key support/resistance."""
        # 1. Try RateXAI market server
        real = await self._server(MCPServerType.MARKET).call("get_levels", {"asset": asset})
        if real and isinstance(real, dict) and "levels" in real:
            try:
                card = LevelsCard(**real)
                card.meta.data_source = "mcp"
                return card
            except Exception:
                logger.debug("Failed to parse real levels for %s", asset)

        # 2. Try Binance OHLCV → computed levels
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

        # 3. LLM research
        price_context = await self._ensure_price_context(asset, price_context)
        llm_result = await self._try_llm_widget("LEVELS", asset, LevelsCard, price_context)
        if llm_result:
            return llm_result

        # 4. Demo fallback
        return self._demo_levels(asset)

    def _demo_levels(self, asset: str) -> LevelsCard:
        d = _DEMO_LEVELS.get(asset.upper())
        if d:
            price = d["price"]
            nearest_s, nearest_r = d["nearest_s"], d["nearest_r"]
            levels = d["levels"]
        else:
            price = 100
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
        # 1. Try RateXAI indicators server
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

        # 2. Try Binance OHLCV → computed indicators
        ohlcv = await fetch_ohlcv(asset, "1h", 200)
        if ohlcv:
            computed = compute_all_indicators(ohlcv)
            if computed:
                try:
                    ind_objects = [IndicatorValue(**ind) for ind in computed["indicators"]]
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

        # 3. LLM research
        price_context = await self._ensure_price_context(asset, price_context)
        llm_result = await self._try_llm_widget("INDICATORS", asset, IndicatorsCard, price_context)
        if llm_result:
            return llm_result

        # 4. Demo fallback
        return self._demo_indicators(asset, timeframe)

    def _demo_indicators(self, asset: str, timeframe: str) -> IndicatorsCard:
        s = _DEMO_INDICATORS.get(asset.upper(), _DEFAULT_INDICATORS)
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
