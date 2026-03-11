"""Scalper Agent — 2h to 24h horizon.

Fast execution focus with tight stops.
Knowledge base: 50+ scalping patterns.
Priorities: speed, precision, tight risk control.
"""

from __future__ import annotations

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel
from models.user_profile import UserProfile


class ScalperAgent(BaseAgent):
    persona_name = "Scalper Agent"
    horizon = "2h-24h"
    default_timeframes = ["1m", "5m", "15m"]
    system_prompt_extra = """\
Scalper-specific rules:
- Tight stops: max 1-2 ATR
- Quick targets: 1:1.5 to 1:3 R:R
- Prefer momentum setups and breakouts
- Prioritize orderbook depth and funding rate signals
- Max position hold: 24 hours
- Use 50+ scalping pattern library for pattern recognition
- Consider liquidation clusters for stop placement
"""

    def _demo_plan(self, snapshot, profile):
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        indicators = p["indicators"]
        stop_distance = atr * 1.0

        if side == OrderSide.BUY:
            entry_price = price * 0.998
            stop = entry_price - stop_distance
            tp_prices = [entry_price + stop_distance * m for m in (1.5, 2.0, 3.0)]
        else:
            entry_price = price * 1.002
            stop = entry_price + stop_distance
            tp_prices = [entry_price - stop_distance * m for m in (1.5, 2.0, 3.0)]

        rsi = indicators.get("RSI_14", "N/A")
        macd = indicators.get("MACD_signal", "N/A")

        return self._template_demo_plan(
            snapshot, profile,
            atr_multiplier=1.0,
            timeframe="15m",
            entries=[EntryOrder(price=round(entry_price, 2), size_pct=100.0)],
            stop=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=50.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=30.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=20.0, label="TP3"),
            ],
            thesis=(
                f"Scalp {'long' if side == OrderSide.BUY else 'short'} on {snapshot.asset}. "
                f"Trend: {p['trend']}. RSI: {rsi}. MACD: {macd}. "
                f"Tight 1-ATR stop with quick 1.5-3x R:R targets. "
                f"Momentum-driven setup with orderbook confirmation."
            ),
            invalidation=(
                f"{'Break below' if side == OrderSide.BUY else 'Break above'} "
                f"${stop:.2f} (1 ATR). Funding rate reversal or "
                f"significant liquidation cascade invalidates entry."
            ),
            cancel_conditions=[
                f"Price {'drops below' if side == OrderSide.BUY else 'rises above'} ${stop:.2f}",
                "Funding rate flips to opposite direction",
                "Liquidation cascade detected",
                "Volume drops >50% within entry window",
            ],
        )
