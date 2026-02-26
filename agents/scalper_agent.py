"""Scalper Agent — 2h to 24h horizon.

Fast execution focus with tight stops.
Knowledge base: 50+ scalping patterns.
Priorities: speed, precision, tight risk control.
"""

from __future__ import annotations

import uuid

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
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

    def _demo_plan(
        self, snapshot: ContextSnapshot, profile: UserProfile
    ) -> TradePlan:
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]

        # Scalper: tight stops (1 ATR), quick targets
        stop_distance = atr * 1.0
        position_size = p["risk_amount"] / stop_distance if stop_distance > 0 else 0
        allocation_pct = min(
            (position_size * price / p["portfolio_value"]) * 100,
            profile.risk_config.max_position_size_pct,
        )

        if side == OrderSide.BUY:
            entry_price = price * 0.998  # Close to market
            stop = entry_price - stop_distance
            tp_prices = [
                entry_price + stop_distance * 1.5,
                entry_price + stop_distance * 2.0,
                entry_price + stop_distance * 3.0,
            ]
        else:
            entry_price = price * 1.002
            stop = entry_price + stop_distance
            tp_prices = [
                entry_price - stop_distance * 1.5,
                entry_price - stop_distance * 2.0,
                entry_price - stop_distance * 3.0,
            ]

        rr = abs(tp_prices[-1] - entry_price) / stop_distance if stop_distance > 0 else 0

        indicators = snapshot.technical.get("indicators", {})
        rsi = indicators.get("RSI_14", "N/A")
        macd = indicators.get("MACD_signal", "N/A")

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe="15m",
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(p["risk_pct"], 2),
            entries=[EntryOrder(price=round(entry_price, 2), size_pct=100.0)],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=50.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=30.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=20.0, label="TP3"),
            ],
            expected_rr=round(rr, 2),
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
