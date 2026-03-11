"""Swing Agent — 1 to 4 week horizon.

Deep analysis with structure-based risk management.
Combines technical, on-chain, news, and macro signals.
"""

from __future__ import annotations

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel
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

    def _demo_plan(self, snapshot, profile):
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]
        indicators = p["indicators"]
        stop_distance = atr * 2.5

        if side == OrderSide.BUY:
            entry1 = supports[0] if supports else price * 0.98
            entry2 = supports[1] if len(supports) > 1 else entry1 * 0.97
            stop = entry2 - stop_distance * 0.3
            tp_prices = (
                resistances[:3] if len(resistances) >= 3
                else [price * 1.05, price * 1.10, price * 1.18]
            )
        else:
            entry1 = resistances[0] if resistances else price * 1.02
            entry2 = resistances[1] if len(resistances) > 1 else entry1 * 1.03
            stop = entry2 + stop_distance * 0.3
            tp_prices = (
                list(reversed(supports[:3])) if len(supports) >= 3
                else [price * 0.95, price * 0.90, price * 0.82]
            )

        return self._template_demo_plan(
            snapshot, profile,
            atr_multiplier=2.5,
            timeframe="1d",
            entries=[
                EntryOrder(price=round(entry1, 2), size_pct=60.0),
                EntryOrder(price=round(entry2, 2), size_pct=40.0),
            ],
            stop=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=30.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=40.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=30.0, label="TP3"),
            ],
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
