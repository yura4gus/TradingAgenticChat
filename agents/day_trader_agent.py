"""Day Trader Agent — 1 to 7 day horizon.

Standard technical analysis with balanced risk management.
Combines TA, on-chain signals, and orderbook data.
"""

from __future__ import annotations

import uuid

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import UserProfile


class DayTraderAgent(BaseAgent):
    persona_name = "Day Trader Agent"
    horizon = "1-7 days"
    default_timeframes = ["15m", "1h", "4h"]
    system_prompt_extra = """\
Day Trader specific rules:
- ATR-based stops: 1.5-2 ATR from entry
- Targets: 1:2 to 1:4 R:R
- Combine technical + on-chain + orderbook signals
- Monitor funding rates and open interest
- Max position hold: 7 days
- Prefer confluence of multiple indicators
- Watch for key support/resistance level reactions
"""

    def _demo_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]

        stop_distance = atr * 1.5
        position_size = p["risk_amount"] / stop_distance if stop_distance > 0 else 0
        allocation_pct = min(
            (position_size * price / p["portfolio_value"]) * 100,
            profile.risk_config.max_position_size_pct,
        )

        if side == OrderSide.BUY:
            entry_price = supports[0] if supports else price * 0.99
            stop = entry_price - stop_distance
            tp_prices = (
                resistances[:3]
                if len(resistances) >= 3
                else [
                    price * 1.03,
                    price * 1.06,
                    price * 1.10,
                ]
            )
        else:
            entry_price = resistances[0] if resistances else price * 1.01
            stop = entry_price + stop_distance
            tp_prices = (
                list(reversed(supports[:3]))
                if len(supports) >= 3
                else [
                    price * 0.97,
                    price * 0.94,
                    price * 0.90,
                ]
            )

        rr = abs(tp_prices[-1] - entry_price) / stop_distance if stop_distance > 0 else 0
        indicators = snapshot.technical.get("indicators", {})

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe=profile.analysis_config.default_timeframes[1]
            if len(profile.analysis_config.default_timeframes) > 1
            else "1h",
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(p["risk_pct"], 2),
            entries=[EntryOrder(price=round(entry_price, 2), size_pct=100.0)],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=40.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=30.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=30.0, label="TP3"),
            ],
            expected_rr=round(rr, 2),
            thesis=(
                f"{'Bullish' if side == OrderSide.BUY else 'Bearish'} day trade on "
                f"{snapshot.asset}. "
                f"Trend: {p['trend']}. MACD: {indicators.get('MACD_signal', 'N/A')}. "
                f"Price near {'support' if side == OrderSide.BUY else 'resistance'} with "
                f"{'positive' if side == OrderSide.BUY else 'negative'} on-chain flow."
            ),
            invalidation=(
                f"{'Break below' if side == OrderSide.BUY else 'Break above'} "
                f"${stop:.2f} invalidates the scenario. "
                f"Watch for reversal in smart money sentiment."
            ),
            cancel_conditions=[
                f"Price {'drops below' if side == OrderSide.BUY else 'rises above'} ${stop:.2f}",
                "Major negative news event",
                "Smart money sentiment reversal",
                "Volume drops below 50% of average",
            ],
        )
