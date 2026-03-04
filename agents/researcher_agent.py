"""Researcher Agent — analysis-only persona.

Provides deep research and analysis without trade execution.
Focuses on narratives, fundamentals, on-chain data, and thesis building.
"""

from __future__ import annotations

import uuid

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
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

    def _demo_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]

        # Research: hypothetical plan with analysis focus
        stop_distance = atr * 2.0

        if side == OrderSide.BUY:
            entry_price = supports[0] if supports else price * 0.97
            stop = entry_price - stop_distance
            tp_prices = (
                resistances[:3]
                if len(resistances) >= 3
                else [
                    price * 1.05,
                    price * 1.12,
                    price * 1.20,
                ]
            )
        else:
            entry_price = resistances[0] if resistances else price * 1.03
            stop = entry_price + stop_distance
            tp_prices = (
                list(reversed(supports[:3]))
                if len(supports) >= 3
                else [
                    price * 0.95,
                    price * 0.88,
                    price * 0.80,
                ]
            )

        rr = abs(tp_prices[-1] - entry_price) / stop_distance if stop_distance > 0 else 0
        indicators = snapshot.technical.get("indicators", {})

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe="1w",
            allocation_pct=0.0,  # Research only
            allocation_risk_units=0.0,
            entries=[EntryOrder(price=round(entry_price, 2), size_pct=100.0)],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=33.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=33.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=34.0, label="TP3"),
            ],
            expected_rr=round(rr, 2),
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
