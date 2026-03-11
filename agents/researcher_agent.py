"""Researcher Agent — analysis-only persona.

Provides deep research and analysis without trade execution.
Focuses on narratives, fundamentals, on-chain data, and thesis building.
"""

from __future__ import annotations

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel
from models.user_profile import UserProfile


class ResearcherAgent(BaseAgent):
    persona_name = "Research Agent"
    horizon = "Analysis-only (no execution)"
    default_timeframes = ["1d", "1w", "1M"]
    system_prompt_extra = """\
Researcher specific rules:
- Focus on analysis, not execution
- Provide thesis with confidence levels
- Deep on-chain analysis and narrative tracking
- Map key levels and scenarios with probabilities
- No position sizing — provide analysis framework only
- Generate hypothetical plans for educational purposes
- Mark plans as "RESEARCH ONLY — NOT FOR EXECUTION"
"""

    def _demo_plan(self, snapshot, profile):
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]
        indicators = p["indicators"]
        stop_distance = atr * 2.0

        if side == OrderSide.BUY:
            entry_price = supports[0] if supports else price * 0.97
            stop = entry_price - stop_distance
            tp_prices = (
                resistances[:3] if len(resistances) >= 3
                else [price * 1.05, price * 1.12, price * 1.20]
            )
        else:
            entry_price = resistances[0] if resistances else price * 1.03
            stop = entry_price + stop_distance
            tp_prices = (
                list(reversed(supports[:3])) if len(supports) >= 3
                else [price * 0.95, price * 0.88, price * 0.80]
            )

        return self._template_demo_plan(
            snapshot, profile,
            atr_multiplier=2.0,
            timeframe="1w",
            entries=[EntryOrder(price=round(entry_price, 2), size_pct=100.0)],
            stop=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=33.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=33.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=34.0, label="TP3"),
            ],
            allocation_pct_override=0.0,
            allocation_risk_override=0.0,
            thesis=(
                f"[RESEARCH ONLY] Analysis of {snapshot.asset}. "
                f"Trend: {p['trend']}. RSI(14): {indicators.get('RSI_14', 'N/A')}. "
                f"MACD: {indicators.get('MACD_signal', 'N/A')}. "
                f"Key levels mapped for scenario analysis. "
                f"On-chain data suggests "
                f"{'accumulation' if side == OrderSide.BUY else 'distribution'} phase."
            ),
            invalidation=(
                f"Thesis invalidated if structure breaks "
                f"{'below' if side == OrderSide.BUY else 'above'} ${stop:.2f}. "
                f"This is a research framework — not a trade recommendation."
            ),
            cancel_conditions=[
                "Research plan — no execution",
                "Review when new data becomes available",
                "Update thesis on macro changes",
            ],
        )
