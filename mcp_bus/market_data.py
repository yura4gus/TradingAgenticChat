"""Real market data from free public APIs (no keys required).

Provides OHLCV, order flow, fear & greed index, and computed technical
indicators from Binance and Alternative.me public endpoints.
"""

from __future__ import annotations

import math
import time
from typing import Any

import httpx

from logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Symbol mappings
# ---------------------------------------------------------------------------

_BINANCE_SYMBOL: dict[str, str] = {
    "BTC": "BTCUSDT",
    "ETH": "ETHUSDT",
    "SOL": "SOLUSDT",
    "BNB": "BNBUSDT",
    "XRP": "XRPUSDT",
    "ADA": "ADAUSDT",
    "AVAX": "AVAXUSDT",
    "DOGE": "DOGEUSDT",
    "DOT": "DOTUSDT",
    "MATIC": "MATICUSDT",
    "LINK": "LINKUSDT",
    "UNI": "UNIUSDT",
    "ATOM": "ATOMUSDT",
    "LTC": "LTCUSDT",
    "NEAR": "NEARUSDT",
    "ARB": "ARBUSDT",
    "OP": "OPUSDT",
    "APT": "APTUSDT",
    "SUI": "SUIUSDT",
    "TIA": "TIAUSDT",
    "SEI": "SEIUSDT",
    "INJ": "INJUSDT",
    "FET": "FETUSDT",
    "RENDER": "RENDERUSDT",
    "WIF": "WIFUSDT",
    "PEPE": "PEPEUSDT",
    "PENDLE": "PENDLEUSDT",
    "JUP": "JUPUSDT",
    "TRX": "TRXUSDT",
    "TON": "TONUSDT",
    "SHIB": "SHIBUSDT",
    "FTM": "FTMUSDT",
    "AAVE": "AAVEUSDT",
    "MKR": "MKRUSDT",
    "CRV": "CRVUSDT",
    "STX": "STXUSDT",
    "RUNE": "RUNEUSDT",
    "IMX": "IMXUSDT",
    "FIL": "FILUSDT",
    "GRT": "GRTUSDT",
    "HBAR": "HBARUSDT",
}

_BINANCE_BASE = "https://api.binance.com/api/v3"
_FEAR_GREED_URL = "https://api.alternative.me/fng/"

# Simple caches
_ohlcv_cache: dict[str, tuple[list[list], float]] = {}
_ticker_cache: dict[str, tuple[dict, float]] = {}
_fng_cache: tuple[dict[str, Any], float] | None = None
_CACHE_TTL = 60  # seconds
_OHLCV_CACHE_TTL = 120  # 2 minutes for OHLCV


# ---------------------------------------------------------------------------
# Raw data fetchers
# ---------------------------------------------------------------------------


async def fetch_ohlcv(symbol: str, interval: str = "1h", limit: int = 200) -> list[list] | None:
    """Fetch OHLCV klines from Binance public API.

    Returns list of [open_time, open, high, low, close, volume, ...] or None.
    """
    pair = _BINANCE_SYMBOL.get(symbol.upper())
    if not pair:
        return None

    cache_key = f"{pair}_{interval}_{limit}"
    cached = _ohlcv_cache.get(cache_key)
    if cached and time.time() - cached[1] < _OHLCV_CACHE_TTL:
        return cached[0]

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{_BINANCE_BASE}/klines",
                params={"symbol": pair, "interval": interval, "limit": limit},
            )
            resp.raise_for_status()
            data = resp.json()
        _ohlcv_cache[cache_key] = (data, time.time())
        return data
    except Exception as exc:
        logger.warning("Binance OHLCV fetch failed for %s: %s", symbol, exc)
        return None


async def fetch_24h_ticker(symbol: str) -> dict[str, Any] | None:
    """Fetch 24h ticker stats from Binance."""
    pair = _BINANCE_SYMBOL.get(symbol.upper())
    if not pair:
        return None

    cached = _ticker_cache.get(pair)
    if cached and time.time() - cached[1] < _CACHE_TTL:
        return cached[0]

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{_BINANCE_BASE}/ticker/24hr",
                params={"symbol": pair},
            )
            resp.raise_for_status()
            data = resp.json()
        _ticker_cache[pair] = (data, time.time())
        return data
    except Exception as exc:
        logger.warning("Binance 24h ticker failed for %s: %s", symbol, exc)
        return None


async def fetch_fear_greed() -> dict[str, Any] | None:
    """Fetch crypto Fear & Greed Index from alternative.me."""
    global _fng_cache
    if _fng_cache and time.time() - _fng_cache[1] < _CACHE_TTL:
        return _fng_cache[0]

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(_FEAR_GREED_URL, params={"limit": 7})
            resp.raise_for_status()
            raw = resp.json()
        if not raw.get("data"):
            return None
        result = {
            "value": int(raw["data"][0]["value"]),
            "label": raw["data"][0]["value_classification"],
            "timestamp": raw["data"][0].get("timestamp", ""),
            "history_7d": [int(d["value"]) for d in raw["data"]],
        }
        _fng_cache = (result, time.time())
        return result
    except Exception as exc:
        logger.warning("Fear & Greed fetch failed: %s", exc)
        return None


async def fetch_orderbook_snapshot(symbol: str, limit: int = 100) -> dict[str, Any] | None:
    """Fetch order book depth from Binance."""
    pair = _BINANCE_SYMBOL.get(symbol.upper())
    if not pair:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{_BINANCE_BASE}/depth",
                params={"symbol": pair, "limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        logger.warning("Binance orderbook failed for %s: %s", symbol, exc)
        return None


async def fetch_recent_trades(symbol: str, limit: int = 1000) -> list[dict] | None:
    """Fetch recent trades from Binance."""
    pair = _BINANCE_SYMBOL.get(symbol.upper())
    if not pair:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{_BINANCE_BASE}/trades",
                params={"symbol": pair, "limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        logger.warning("Binance trades failed for %s: %s", symbol, exc)
        return None


# ---------------------------------------------------------------------------
# Technical indicator calculations
# ---------------------------------------------------------------------------


def _ema(values: list[float], period: int) -> list[float]:
    """Exponential moving average."""
    if len(values) < period:
        return []
    k = 2 / (period + 1)
    ema_vals = [sum(values[:period]) / period]
    for v in values[period:]:
        ema_vals.append(v * k + ema_vals[-1] * (1 - k))
    return ema_vals


def _sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def compute_rsi(closes: list[float], period: int = 14) -> float | None:
    """Compute RSI from close prices."""
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(0, delta))
        losses.append(max(0, -delta))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - 100 / (1 + rs), 1)


def compute_macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> dict[str, float] | None:
    """Compute MACD line, signal, and histogram."""
    if len(closes) < slow + signal:
        return None
    ema_fast = _ema(closes, fast)
    ema_slow = _ema(closes, slow)
    # Align lengths
    offset = slow - fast
    macd_line = [f - s for f, s in zip(ema_fast[offset:], ema_slow)]
    if len(macd_line) < signal:
        return None
    signal_line = _ema(macd_line, signal)
    histogram = macd_line[-1] - signal_line[-1]
    return {
        "macd": round(macd_line[-1], 4),
        "signal": round(signal_line[-1], 4),
        "histogram": round(histogram, 4),
    }


def compute_bollinger(
    closes: list[float], period: int = 20, std_dev: float = 2.0
) -> dict[str, float] | None:
    """Compute Bollinger Bands."""
    if len(closes) < period:
        return None
    window = closes[-period:]
    middle = sum(window) / period
    variance = sum((x - middle) ** 2 for x in window) / period
    std = math.sqrt(variance)
    return {
        "upper": round(middle + std_dev * std, 2),
        "middle": round(middle, 2),
        "lower": round(middle - std_dev * std, 2),
    }


def compute_stochastic(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> dict[str, float] | None:
    """Compute Stochastic %K and %D."""
    if len(closes) < period:
        return None
    h = max(highs[-period:])
    l = min(lows[-period:])
    if h == l:
        return {"k": 50.0, "d": 50.0}
    k = (closes[-1] - l) / (h - l) * 100
    # Simple %D as 3-period SMA of %K approximation
    return {"k": round(k, 1), "d": round(k, 1)}


def compute_adx(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> float | None:
    """Simplified ADX calculation."""
    if len(closes) < period * 2:
        return None
    tr_list = []
    plus_dm = []
    minus_dm = []
    for i in range(1, len(closes)):
        h, l, pc = highs[i], lows[i], closes[i - 1]
        tr_list.append(max(h - l, abs(h - pc), abs(l - pc)))
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm.append(up if up > down and up > 0 else 0)
        minus_dm.append(down if down > up and down > 0 else 0)

    atr = sum(tr_list[-period:]) / period
    if atr == 0:
        return None
    plus_di = sum(plus_dm[-period:]) / period / atr * 100
    minus_di = sum(minus_dm[-period:]) / period / atr * 100
    if plus_di + minus_di == 0:
        return 0.0
    dx = abs(plus_di - minus_di) / (plus_di + minus_di) * 100
    return round(dx, 1)


def compute_atr(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> float | None:
    """Average True Range."""
    if len(closes) < period + 1:
        return None
    tr_list = []
    for i in range(1, len(closes)):
        h, l, pc = highs[i], lows[i], closes[i - 1]
        tr_list.append(max(h - l, abs(h - pc), abs(l - pc)))
    return round(sum(tr_list[-period:]) / period, 4)


def compute_cci(
    highs: list[float], lows: list[float], closes: list[float], period: int = 20
) -> float | None:
    """Commodity Channel Index."""
    if len(closes) < period:
        return None
    tp = [(h + l + c) / 3 for h, l, c in zip(highs[-period:], lows[-period:], closes[-period:])]
    mean_tp = sum(tp) / period
    mean_dev = sum(abs(t - mean_tp) for t in tp) / period
    if mean_dev == 0:
        return 0.0
    return round((tp[-1] - mean_tp) / (0.015 * mean_dev), 1)


def compute_obv(closes: list[float], volumes: list[float]) -> str:
    """On-Balance Volume trend."""
    if len(closes) < 20:
        return "neutral"
    obv = 0.0
    obv_vals = []
    for i in range(1, len(closes)):
        if closes[i] > closes[i - 1]:
            obv += volumes[i]
        elif closes[i] < closes[i - 1]:
            obv -= volumes[i]
        obv_vals.append(obv)
    if len(obv_vals) < 10:
        return "neutral"
    recent = sum(obv_vals[-5:]) / 5
    earlier = sum(obv_vals[-10:-5]) / 5
    if recent > earlier * 1.02:
        return "Rising"
    if recent < earlier * 0.98:
        return "Falling"
    return "Flat"


def compute_vwap(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
) -> float | None:
    """Volume-Weighted Average Price (from recent session)."""
    if not volumes or len(closes) < 2:
        return None
    tp_vol = sum((h + l + c) / 3 * v for h, l, c, v in zip(highs, lows, closes, volumes))
    total_vol = sum(volumes)
    if total_vol == 0:
        return None
    return round(tp_vol / total_vol, 2)


def compute_all_indicators(ohlcv: list[list]) -> dict[str, Any] | None:
    """Compute all technical indicators from Binance klines.

    Returns a dict with indicator values ready for the INDICATORS widget.
    """
    if not ohlcv or len(ohlcv) < 50:
        return None

    opens = [float(k[1]) for k in ohlcv]
    highs = [float(k[2]) for k in ohlcv]
    lows = [float(k[3]) for k in ohlcv]
    closes = [float(k[4]) for k in ohlcv]
    volumes = [float(k[5]) for k in ohlcv]

    rsi = compute_rsi(closes)
    macd = compute_macd(closes)
    bb = compute_bollinger(closes)
    stoch = compute_stochastic(highs, lows, closes)
    adx = compute_adx(highs, lows, closes)
    atr = compute_atr(highs, lows, closes)
    cci = compute_cci(highs, lows, closes)
    obv_trend = compute_obv(closes, volumes)
    vwap = compute_vwap(highs[-24:], lows[-24:], closes[-24:], volumes[-24:])

    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    ema200 = _ema(closes, 200) if len(closes) >= 200 else []

    current = closes[-1]

    # Count buy/sell/neutral signals
    buy = sell = neutral = 0
    indicators = []

    # RSI
    if rsi is not None:
        if rsi < 30:
            sig, buy = "oversold", buy + 1
        elif rsi > 70:
            sig, sell = "overbought", sell + 1
        elif rsi < 45:
            sig, sell = "bearish", sell + 1
        elif rsi > 55:
            sig, buy = "bullish", buy + 1
        else:
            sig, neutral = "neutral", neutral + 1
        indicators.append({"name": "RSI (14)", "value": str(rsi), "signal": sig, "timeframe": "1h"})

    # MACD
    if macd:
        if macd["histogram"] > 0:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append(
            {"name": "MACD", "value": str(macd["macd"]), "signal": sig, "timeframe": "1h"}
        )

    # EMA 20
    if ema20:
        val = round(ema20[-1], 2)
        if current > val:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append({"name": "EMA (20)", "value": str(val), "signal": sig, "timeframe": "1h"})

    # EMA 50
    if ema50:
        val = round(ema50[-1], 2)
        if current > val:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append({"name": "EMA (50)", "value": str(val), "signal": sig, "timeframe": "1h"})

    # EMA 200
    if ema200:
        val = round(ema200[-1], 2)
        if current > val:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append(
            {"name": "EMA (200)", "value": str(val), "signal": sig, "timeframe": "1h"}
        )

    # Bollinger Bands
    if bb:
        if current < bb["lower"]:
            sig, buy = "bullish", buy + 1
        elif current > bb["upper"]:
            sig, sell = "bearish", sell + 1
        else:
            sig, neutral = "neutral", neutral + 1
        indicators.append(
            {
                "name": "Bollinger Bands",
                "value": f"{bb['lower']}/{bb['middle']}/{bb['upper']}",
                "signal": sig,
                "timeframe": "1h",
            }
        )

    # Stochastic
    if stoch:
        if stoch["k"] < 20:
            sig, buy = "oversold", buy + 1
        elif stoch["k"] > 80:
            sig, sell = "overbought", sell + 1
        elif stoch["k"] < 40:
            sig, sell = "bearish", sell + 1
        elif stoch["k"] > 60:
            sig, buy = "bullish", buy + 1
        else:
            sig, neutral = "neutral", neutral + 1
        indicators.append(
            {"name": "Stochastic", "value": f"{stoch['k']}", "signal": sig, "timeframe": "1h"}
        )

    # ADX
    if adx is not None:
        if adx > 25:
            sig, buy = "bullish", buy + 1
        else:
            sig, neutral = "neutral", neutral + 1
        indicators.append({"name": "ADX", "value": str(adx), "signal": sig, "timeframe": "1h"})

    # ATR
    if atr is not None:
        indicators.append(
            {"name": "ATR (14)", "value": str(atr), "signal": "neutral", "timeframe": "1h"}
        )
        neutral += 1

    # CCI
    if cci is not None:
        if cci > 100:
            sig, sell = "overbought", sell + 1
        elif cci < -100:
            sig, buy = "oversold", buy + 1
        elif cci > 0:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append({"name": "CCI", "value": str(cci), "signal": sig, "timeframe": "1h"})

    # OBV
    obv_sig = (
        "bullish" if "Rising" in obv_trend else ("bearish" if "Falling" in obv_trend else "neutral")
    )
    if obv_sig == "bullish":
        buy += 1
    elif obv_sig == "bearish":
        sell += 1
    else:
        neutral += 1
    indicators.append({"name": "OBV", "value": obv_trend, "signal": obv_sig, "timeframe": "1h"})

    # VWAP
    if vwap:
        if current > vwap:
            sig, buy = "bullish", buy + 1
        else:
            sig, sell = "bearish", sell + 1
        indicators.append({"name": "VWAP", "value": str(vwap), "signal": sig, "timeframe": "1h"})

    # Overall signal
    total = buy + sell + neutral
    if total == 0:
        overall = "neutral"
    elif buy >= sell * 2:
        overall = "strong_buy"
    elif buy > sell:
        overall = "buy"
    elif sell >= buy * 2:
        overall = "strong_sell"
    elif sell > buy:
        overall = "sell"
    else:
        overall = "neutral"

    return {
        "overall_signal": overall,
        "buy_count": buy,
        "sell_count": sell,
        "neutral_count": neutral,
        "indicators": indicators,
        "current_price": current,
    }


def compute_levels_from_ohlcv(ohlcv: list[list], current_price: float) -> dict[str, Any] | None:
    """Derive support/resistance levels from OHLCV data.

    Uses pivot points, recent highs/lows, and round numbers.
    """
    if not ohlcv or len(ohlcv) < 24:
        return None

    highs = [float(k[2]) for k in ohlcv]
    lows = [float(k[3]) for k in ohlcv]
    closes = [float(k[4]) for k in ohlcv]
    volumes = [float(k[5]) for k in ohlcv]

    levels = []

    # Daily pivot point (from last 24 candles if hourly)
    h24 = max(highs[-24:])
    l24 = min(lows[-24:])
    c24 = closes[-1]
    pivot = (h24 + l24 + c24) / 3
    r1 = 2 * pivot - l24
    s1 = 2 * pivot - h24
    r2 = pivot + (h24 - l24)
    s2 = pivot - (h24 - l24)

    levels.append(
        {
            "price": round(pivot, 2),
            "label": "Daily Pivot",
            "level_type": "pivot",
            "strength": "medium",
            "touches": 1,
            "source": "Pivot Points",
        }
    )
    levels.append(
        {
            "price": round(s1, 2),
            "label": "S1 (Pivot)",
            "level_type": "support",
            "strength": "medium",
            "touches": 2,
            "source": "Pivot Points",
        }
    )
    levels.append(
        {
            "price": round(r1, 2),
            "label": "R1 (Pivot)",
            "level_type": "resistance",
            "strength": "medium",
            "touches": 2,
            "source": "Pivot Points",
        }
    )
    levels.append(
        {
            "price": round(s2, 2),
            "label": "S2 (Pivot)",
            "level_type": "support",
            "strength": "strong",
            "touches": 3,
            "source": "Pivot Points",
        }
    )
    levels.append(
        {
            "price": round(r2, 2),
            "label": "R2 (Pivot)",
            "level_type": "resistance",
            "strength": "strong",
            "touches": 3,
            "source": "Pivot Points",
        }
    )

    # Weekly high/low (last 168 candles for hourly, or use available)
    wk_len = min(168, len(highs))
    wk_high = max(highs[-wk_len:])
    wk_low = min(lows[-wk_len:])
    levels.append(
        {
            "price": round(wk_high, 2),
            "label": "Weekly High",
            "level_type": "resistance",
            "strength": "strong",
            "touches": 1,
            "source": "Historical Data",
        }
    )
    levels.append(
        {
            "price": round(wk_low, 2),
            "label": "Weekly Low",
            "level_type": "support",
            "strength": "strong",
            "touches": 1,
            "source": "Historical Data",
        }
    )

    # 24h high/low
    levels.append(
        {
            "price": round(h24, 2),
            "label": "24h High",
            "level_type": "resistance",
            "strength": "medium",
            "touches": 1,
            "source": "Recent Price Action",
        }
    )
    levels.append(
        {
            "price": round(l24, 2),
            "label": "24h Low",
            "level_type": "support",
            "strength": "medium",
            "touches": 1,
            "source": "Recent Price Action",
        }
    )

    # Fibonacci retracements from weekly range
    fib_range = wk_high - wk_low
    if fib_range > 0:
        for fib, label in [(0.236, "23.6%"), (0.382, "38.2%"), (0.5, "50%"), (0.618, "61.8%")]:
            fib_price = wk_high - fib * fib_range
            lt = "support" if fib_price < current_price else "resistance"
            levels.append(
                {
                    "price": round(fib_price, 2),
                    "label": f"Fib {label}",
                    "level_type": "fibo" if lt == "support" else "fibo",
                    "strength": "medium" if fib in (0.382, 0.618) else "weak",
                    "touches": 2,
                    "source": "Fibonacci",
                }
            )

    # EMA levels
    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    if ema20:
        val = round(ema20[-1], 2)
        lt = "support" if val < current_price else "resistance"
        levels.append(
            {
                "price": val,
                "label": "EMA 20",
                "level_type": lt,
                "strength": "medium",
                "touches": 3,
                "source": "Moving Average",
            }
        )
    if ema50:
        val = round(ema50[-1], 2)
        lt = "support" if val < current_price else "resistance"
        levels.append(
            {
                "price": val,
                "label": "EMA 50",
                "level_type": lt,
                "strength": "strong",
                "touches": 4,
                "source": "Moving Average",
            }
        )

    # Sort by price
    levels.sort(key=lambda x: x["price"])

    # Find nearest support and resistance
    supports = [l for l in levels if l["price"] < current_price]
    resistances = [l for l in levels if l["price"] > current_price]
    nearest_s = supports[-1]["price"] if supports else current_price * 0.97
    nearest_r = resistances[0]["price"] if resistances else current_price * 1.03
    range_pct = round((nearest_r - nearest_s) / current_price * 100, 2) if current_price else 0

    return {
        "levels": levels,
        "nearest_support": nearest_s,
        "nearest_resistance": nearest_r,
        "range_pct": range_pct,
        "current_price": current_price,
    }


def compute_flow_from_ticker(ticker: dict[str, Any]) -> dict[str, Any] | None:
    """Derive flow pressure data from Binance 24h ticker."""
    if not ticker:
        return None

    try:
        volume = float(ticker.get("quoteVolume", 0))
        price_change_pct = float(ticker.get("priceChangePercent", 0))
        count = int(ticker.get("count", 0))
        high = float(ticker.get("highPrice", 0))
        low = float(ticker.get("lowPrice", 0))
        open_p = float(ticker.get("openPrice", 0))
        last = float(ticker.get("lastPrice", 0))
    except (ValueError, TypeError):
        return None

    if volume == 0:
        return None

    # Estimate buy/sell split from price action and volume
    # If price went up, more buying pressure; if down, more selling
    if price_change_pct > 2:
        buy_pct = min(65, 52 + price_change_pct)
    elif price_change_pct < -2:
        buy_pct = max(35, 48 + price_change_pct)
    else:
        buy_pct = 50 + price_change_pct / 2

    sell_pct = 100 - buy_pct
    buy_vol = volume * buy_pct / 100
    sell_vol = volume * sell_pct / 100
    net = buy_vol - sell_vol

    # Determine bias
    if buy_pct > 55:
        bias = "bullish"
    elif sell_pct > 55:
        bias = "bearish"
    else:
        bias = "neutral"

    strength = int(max(buy_pct, sell_pct))

    return {
        "overall_bias": bias,
        "bias_strength": strength,
        "buy_pct_24h": round(buy_pct, 1),
        "sell_pct_24h": round(sell_pct, 1),
        "volume_24h": volume,
        "buy_volume_24h": buy_vol,
        "sell_volume_24h": sell_vol,
        "net_flow_24h": net,
        "trade_count_24h": count,
        "high_24h": high,
        "low_24h": low,
    }


async def fetch_all_market_data(symbol: str) -> dict[str, Any]:
    """Fetch all available market data for a symbol in parallel.

    Returns a dict with keys: ohlcv, ticker, fear_greed, indicators, levels, flow.
    Each may be None if the fetch failed.
    """
    import asyncio

    ohlcv_task = fetch_ohlcv(symbol, "1h", 200)
    ticker_task = fetch_24h_ticker(symbol)
    fng_task = fetch_fear_greed()

    ohlcv, ticker, fng = await asyncio.gather(
        ohlcv_task,
        ticker_task,
        fng_task,
        return_exceptions=True,
    )

    # Handle exceptions
    if isinstance(ohlcv, Exception):
        logger.warning("OHLCV fetch error: %s", ohlcv)
        ohlcv = None
    if isinstance(ticker, Exception):
        logger.warning("Ticker fetch error: %s", ticker)
        ticker = None
    if isinstance(fng, Exception):
        logger.warning("FNG fetch error: %s", fng)
        fng = None

    indicators = compute_all_indicators(ohlcv) if ohlcv else None
    current_price = float(ohlcv[-1][4]) if ohlcv else (float(ticker["lastPrice"]) if ticker else 0)
    levels = compute_levels_from_ohlcv(ohlcv, current_price) if ohlcv else None
    flow = compute_flow_from_ticker(ticker) if ticker else None

    return {
        "ohlcv": ohlcv,
        "ticker": ticker,
        "fear_greed": fng,
        "indicators": indicators,
        "levels": levels,
        "flow": flow,
        "current_price": current_price,
    }
