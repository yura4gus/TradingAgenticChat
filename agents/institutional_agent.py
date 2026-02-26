"""Institutional Agent — 3 to 12 month horizon.

Large positions, macro focus, DCA-based entry.
Suitable for portfolio-scale allocations with long-term thesis.
"""

from __future__ import annotations

import uuid

from agents.base import BaseAgent
from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import UserProfile


class InstitutionalAgent(BaseAgent):
    persona_name = "Institutional Agent"
    horizon = "3-12 months"
    default_timeframes = ["1d", "1w", "1M"]
    system_prompt_extra = """\
Institutional specific rules:
- Macro-first approach: consider macro cycles, regulatory environment
- Large position sizing with staged DCA entries (3-5 tranches)
- Wide stops based on monthly structure
- Targets: key macro levels and cycle projections
- Consider correlation with TradFi (SPX, DXY, bonds)
- Monitor ETF flows, institutional positioning
- Max drawdown tolerance: higher for long-term thesis
- Consider on-chain accumulation/distribution cycles
"""

    def _demo_plan(
        self, snapshot: ContextSnapshot, profile: UserProfile
    ) -> TradePlan:
        p = self._base_plan_params(snapshot, profile)
        price, atr, side = p["price"], p["atr"], p["side"]
        supports, resistances = p["supports"], p["resistances"]

        # Institutional: wide stops, 3-tranche DCA
        stop_distance = atr * 4.0
        position_size = p["risk_amount"] / stop_distance if stop_distance > 0 else 0
        allocation_pct = min(
            (position_size * price / p["portfolio_value"]) * 100,
            profile.risk_config.max_position_size_pct,
        )

        if side == OrderSide.BUY:
            entry1 = price * 0.99
            entry2 = supports[0] if supports else price * 0.95
            entry3 = supports[1] if len(supports) > 1 else price * 0.90
            stop = entry3 - stop_distance * 0.5
            tp_prices = [
                resistances[0] if resistances else price * 1.15,
                resistances[1] if len(resistances) > 1 else price * 1.30,
                resistances[2] if len(resistances) > 2 else price * 1.50,
            ]
        else:
            entry1 = price * 1.01
            entry2 = resistances[0] if resistances else price * 1.05
            entry3 = resistances[1] if len(resistances) > 1 else price * 1.10
            stop = entry3 + stop_distance * 0.5
            tp_prices = [
                supports[0] if supports else price * 0.85,
                supports[1] if len(supports) > 1 else price * 0.70,
                supports[2] if len(supports) > 2 else price * 0.55,
            ]

        avg_entry = entry1 * 0.4 + entry2 * 0.35 + entry3 * 0.25
        actual_stop_dist = abs(avg_entry - stop)
        rr = abs(tp_prices[-1] - avg_entry) / actual_stop_dist if actual_stop_dist > 0 else 0
        indicators = snapshot.technical.get("indicators", {})

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe="1M",
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(p["risk_pct"], 2),
            entries=[
                EntryOrder(price=round(entry1, 2), size_pct=40.0),
                EntryOrder(price=round(entry2, 2), size_pct=35.0),
                EntryOrder(price=round(entry3, 2), size_pct=25.0),
            ],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=30.0, label="TP1"),
                TakeProfitLevel(price=round(tp_prices[1], 2), close_pct=35.0, label="TP2"),
                TakeProfitLevel(price=round(tp_prices[2], 2), close_pct=35.0, label="TP3"),
            ],
            expected_rr=round(rr, 2),
            thesis=(
                f"Institutional {'accumulation' if side == OrderSide.BUY else 'distribution'} "
                f"on {snapshot.asset}. Macro cycle: {p['trend']}. "
                f"RSI(weekly): {indicators.get('RSI_14', 'N/A')}. "
                f"3-tranche DCA into key structural levels. "
                f"ETF flows and institutional positioning support the thesis."
            ),
            invalidation=(
                f"Monthly close {'below' if side == OrderSide.BUY else 'above'} "
                f"${stop:.2f} invalidates the macro thesis. "
                f"Major regulatory shift or macro regime change (Fed, DXY) "
                f"requires thesis reassessment."
            ),
            cancel_conditions=[
                f"Monthly close {'below' if side == OrderSide.BUY else 'above'} ${stop:.2f}",
                "Macro regime shift (recession, regulatory ban)",
                "ETF flow reversal sustained >2 weeks",
                "Correlation breakdown with risk assets",
                "Protocol-level existential risk",
            ],
        )
