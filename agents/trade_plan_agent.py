"""Trade plan generation agent.

Takes a context snapshot + user profile and produces a structured TradePlan.
Uses Claude as the reasoning engine to analyze the snapshot and build the plan.
"""

from __future__ import annotations

import json
import uuid

try:
    from anthropic import AsyncAnthropic
except ImportError:
    AsyncAnthropic = None  # type: ignore[assignment,misc]

from context.snapshot import ContextSnapshot
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import UserProfile

_SYSTEM_PROMPT = """\
You are a professional crypto trading analyst inside the RateXAI terminal.
You receive a unified context snapshot and a user profile.
Your job is to produce a precise, actionable trade plan as structured JSON.

Rules:
- Base your analysis ONLY on the snapshot data provided
- Respect the user's risk config (risk per trade, max position size)
- Calculate allocation from the portfolio data
- Provide clear thesis and invalidation
- Be specific about prices (use snapshot price levels)
- Output ONLY valid JSON matching the required schema, no extra text

Required JSON schema:
{
  "asset": "string",
  "side": "buy" | "sell",
  "timeframe": "string",
  "allocation_pct": number,
  "allocation_risk_units": number,
  "entries": [{"price": number, "size_pct": number}],
  "stop_loss": number,
  "take_profits": [{"price": number, "close_pct": number, "label": "string"}],
  "expected_rr": number,
  "thesis": "string",
  "invalidation": "string",
  "cancel_conditions": ["string"]
}
"""


class TradePlanAgent:
    """Agent that generates trade plans from context snapshots."""

    def __init__(self, api_key: str = ""):
        self.client = (
            AsyncAnthropic(api_key=api_key) if api_key and AsyncAnthropic is not None else None
        )

    async def generate_plan(
        self,
        snapshot: ContextSnapshot,
        profile: UserProfile,
    ) -> TradePlan:
        """Generate a trade plan from snapshot and profile.

        If an LLM client is available, uses Claude for reasoning.
        Otherwise falls back to a rule-based demo plan.
        """
        if self.client:
            return await self._llm_plan(snapshot, profile)
        return self._demo_plan(snapshot, profile)

    async def _llm_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        """Generate plan using Claude."""
        user_msg = (
            f"Context snapshot:\n{json.dumps(snapshot.model_dump(), indent=2, default=str)}\n\n"
            f"User profile:\n{json.dumps(profile.model_dump(), indent=2)}\n\n"
            "Generate a trade plan for this asset based on the snapshot."
        )

        response = await self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )

        text = response.content[0].text
        # Extract JSON from response
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]

        data = json.loads(text.strip())
        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=data["asset"],
            side=OrderSide(data["side"]),
            timeframe=data["timeframe"],
            allocation_pct=data["allocation_pct"],
            allocation_risk_units=data["allocation_risk_units"],
            entries=[EntryOrder(**e, order_type="limit") for e in data["entries"]],
            stop_loss=data["stop_loss"],
            take_profits=[TakeProfitLevel(**tp) for tp in data["take_profits"]],
            expected_rr=data["expected_rr"],
            thesis=data["thesis"],
            invalidation=data["invalidation"],
            cancel_conditions=data["cancel_conditions"],
        )

    def _demo_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        """Rule-based demo plan for when no LLM is available."""
        ta = snapshot.technical
        price = ta.get("price", 100.0)
        atr = ta.get("indicators", {}).get("ATR_14", price * 0.03)
        trend = ta.get("trend", "neutral")

        side = OrderSide.BUY if trend in ("uptrend", "neutral") else OrderSide.SELL
        risk_pct = profile.risk_config.risk_per_trade_pct

        # Calculate based on profile
        portfolio_value = snapshot.portfolio.get("total_value_usd", 10000)
        risk_amount = portfolio_value * (risk_pct / 100)
        stop_distance = atr * 1.5
        position_size = risk_amount / stop_distance if stop_distance > 0 else 0
        allocation_pct = min(
            (position_size * price / portfolio_value) * 100,
            profile.risk_config.max_position_size_pct,
        )

        supports = ta.get("support_levels", [price * 0.95])
        resistances = ta.get("resistance_levels", [price * 1.05])

        if side == OrderSide.BUY:
            entry_price = supports[0] if supports else price * 0.98
            stop = entry_price - stop_distance
            tp_prices = (
                resistances[:3] if resistances else [price * 1.03, price * 1.06, price * 1.10]
            )
        else:
            entry_price = resistances[0] if resistances else price * 1.02
            stop = entry_price + stop_distance
            tp_prices = (
                list(reversed(supports[:3]))
                if supports
                else [price * 0.97, price * 0.94, price * 0.90]
            )

        rr = abs(tp_prices[-1] - entry_price) / stop_distance if stop_distance > 0 else 0

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=side,
            timeframe=profile.analysis_config.default_timeframes[1]
            if len(profile.analysis_config.default_timeframes) > 1
            else "1h",
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(risk_pct, 2),
            entries=[
                EntryOrder(price=round(entry_price, 2), size_pct=100.0),
            ],
            stop_loss=round(stop, 2),
            take_profits=[
                TakeProfitLevel(price=round(tp_prices[0], 2), close_pct=40.0, label="TP1"),
                TakeProfitLevel(
                    price=round(tp_prices[1], 2)
                    if len(tp_prices) > 1
                    else round(tp_prices[0] * 1.03, 2),
                    close_pct=30.0,
                    label="TP2",
                ),
                TakeProfitLevel(
                    price=round(tp_prices[2], 2)
                    if len(tp_prices) > 2
                    else round(tp_prices[0] * 1.06, 2),
                    close_pct=30.0,
                    label="TP3",
                ),
            ],
            expected_rr=round(rr, 2),
            thesis=(
                f"{'Bullish' if side == OrderSide.BUY else 'Bearish'} setup on "
                f"{snapshot.asset}. "
                f"Trend: {trend}. MACD: {ta.get('indicators', {}).get('MACD_signal', 'N/A')}. "
                f"Price near {'support' if side == OrderSide.BUY else 'resistance'} with "
                f"{'positive' if side == OrderSide.BUY else 'negative'} on-chain flow."
            ),
            invalidation=f"{'Break below' if side == OrderSide.BUY else 'Break above'} "
            f"${stop:.2f} invalidates the scenario. "
            f"Watch for reversal in smart money sentiment.",
            cancel_conditions=[
                f"Price {'drops below' if side == OrderSide.BUY else 'rises above'} ${stop:.2f}",
                "Major negative news event",
                "Smart money sentiment reversal",
                "Volume drops below 50% of average",
            ],
        )
