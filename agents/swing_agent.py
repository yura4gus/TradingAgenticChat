"""Swing Agent — 1 to 4 week horizon.

Deep analysis with structure-based risk management.
Combines technical, on-chain, news, and macro signals.
"""

from __future__ import annotations

import uuid

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import UserProfile


class SwingAgent(BaseAgent):
    persona_name = "Swing Trader Agent"
    horizon = "1-4 weeks"
    default_timeframes = ["4h", "1d", "1w"]
    system_prompt_extra = """\
Swing Trader specific rules:
- Structure-based stops: below/above key structure levels
- Targets: 1:3 to 1:5 R:R
- Deep analysis combining technical + on-chain + news + macro
- Watch weekly trend and daily structure
- Max position hold: 4 weeks
- Use staged entries (DCA into position)
- Monitor weekly closing levels
- Prefer high-conviction setups with clear invalidation
"""

    def _demo_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]

        # Swing: wider stops, staged entries
        stop_distance = atr * 2.5
        position_size = p["risk_amount"] / stop_distance if stop_distance > 0 else 0
        allocation_pct = min(
            (position_size * price / p["portfolio_value"]) * 100,
            profile.risk_config.max_position_size_pct,
        )

        if side == OrderSide.BUY:
            entry1 = supports[0] if supports else price * 0.98
            entry2 = supports[1] if len(supports) > 1 else entry1 * 0.97
            stop = entry2 - stop_distance * 0.3  # Below second support
            tp_prices = (
                resistances[:3]
                if len(resistances) >= 3
                else [
                    price * 1.05,
                    price * 1.10,
                    price * 1.18,
                ]
            )
        else:
            entry1 = resistances[0] if resistances else price * 1.02
            entry2 = resistances[1] if len(resistances) > 1 else entry1 * 1.03
            stop = entry2 + stop_distance * 0.3
            tp_prices = (
                list(reversed(supports[:3]))
                if len(supports) >= 3
                else [
                    price * 0.95,
                    price * 0.90,
                    price * 0.82,
                ]
            )

        avg_entry = entry1 * 0.6 + entry2 * 0.4
        actual_stop_dist = abs(avg_entry - stop)
        rr = abs(tp_prices[-1] - avg_entry) / actual_stop_dist if actual_stop_dist > 0 else 0
        indicators = snapshot.technical.get("indicators", {})

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe="1d",
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(p["risk_pct"], 2),
            entries=[
                EntryOrder(price=round(entry1, 2), size_pct=60.0),
                EntryOrder(price=round(entry2, 2), size_pct=40.0),
            ],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=30.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=40.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=30.0, label="TP3"),
            ],
            expected_rr=round(rr, 2),
            thesis=(
                f"Swing {'long' if side == OrderSide.BUY else 'short'} on {snapshot.asset}. "
                f"Weekly trend: {p['trend']}. RSI(14): {indicators.get('RSI_14', 'N/A')}. "
                f"Staged entry at key structure levels with wide targets. "
                f"On-chain data supports "
                f"{'accumulation' if side == OrderSide.BUY else 'distribution'}."
            ),
            invalidation=(
                f"Weekly close {'below' if side == OrderSide.BUY else 'above'} "
                f"${stop:.2f} invalidates the structure. "
                f"Macro shift or major protocol event changes thesis."
            ),
            cancel_conditions=[
                f"Weekly close {'below' if side == OrderSide.BUY else 'above'} ${stop:.2f}",
                "Macro regime change (Fed pivot, regulation)",
                "On-chain flow reversal (whale distribution)",
                "Volume structure breakdown",
                "Correlated asset breakdown",
            ],
        )
