"""Base agent interface for all trading personas.

Each persona (Scalper, DayTrader, Swing, Researcher, Institutional)
extends BaseAgent with persona-specific configuration and reasoning.
"""

from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from typing import Any

from context.snapshot import ContextSnapshot
from llm.provider import DemoProvider, LLMProvider, LLMResponse
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import UserProfile


class BaseAgent(ABC):
    """Abstract base for all trading agent personas."""

    # Subclasses override these
    persona_name: str = "base"
    horizon: str = ""  # e.g. "2h-24h", "1-7d", "1-4w", "3-12mo"
    default_timeframes: list[str] = ["1h", "4h", "1d"]
    system_prompt_extra: str = ""

    _BASE_SYSTEM_PROMPT = """\
You are {persona_name}, a professional crypto trading agent inside the RateXAI terminal.
Horizon: {horizon}.
You receive a unified context snapshot and a user profile.
Your job is to produce a precise, actionable trade plan as structured JSON.

Rules:
- Base your analysis ONLY on the snapshot data provided
- Respect the user's risk config (risk per trade, max position size)
- Calculate allocation from the portfolio data
- Provide clear thesis and invalidation
- Be specific about prices (use snapshot price levels)
- Output ONLY valid JSON matching the required schema, no extra text
{extra}

Required JSON schema:
{{
  "asset": "string",
  "side": "buy" | "sell",
  "timeframe": "string",
  "allocation_pct": number,
  "allocation_risk_units": number,
  "entries": [{{"price": number, "size_pct": number}}],
  "stop_loss": number,
  "take_profits": [{{"price": number, "close_pct": number, "label": "string"}}],
  "expected_rr": number,
  "thesis": "string",
  "invalidation": "string",
  "cancel_conditions": ["string"]
}}
"""

    def __init__(self, llm: LLMProvider | None = None, api_key: str = ""):
        """Initialize agent with an LLM provider.

        Args:
            llm: LLM provider instance. If None, falls back to legacy behavior.
            api_key: Legacy parameter — Anthropic API key. Used when llm is None.
        """
        if llm is not None:
            self.llm = llm
        elif api_key:
            # Legacy: create Claude provider from raw key
            from llm.provider import ClaudeProvider

            self.llm = ClaudeProvider(api_key=api_key)
        else:
            self.llm = DemoProvider()

    @property
    def system_prompt(self) -> str:
        return self._BASE_SYSTEM_PROMPT.format(
            persona_name=self.persona_name,
            horizon=self.horizon,
            extra=self.system_prompt_extra,
        )

    @property
    def provider_name(self) -> str:
        """Name of the active LLM provider."""
        return self.llm.name

    @property
    def model_id(self) -> str:
        """Active model identifier."""
        return self.llm.model_id

    async def generate_plan(
        self,
        snapshot: ContextSnapshot,
        profile: UserProfile,
    ) -> TradePlan:
        # Track agent involvement in active SourceTracker
        try:
            from chat.source_tracker import get_tracker

            tracker = get_tracker()
            if tracker:
                tracker.record_agent(self.persona_name)
        except Exception:
            pass

        if isinstance(self.llm, DemoProvider):
            return self._demo_plan(snapshot, profile)
        return await self._llm_plan(snapshot, profile)

    async def _llm_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        user_msg = (
            f"Context snapshot:\n{json.dumps(snapshot.model_dump(), indent=2, default=str)}\n\n"
            f"User profile:\n{json.dumps(profile.model_dump(), indent=2)}\n\n"
            f"Generate a {self.persona_name} trade plan for this asset."
        )

        response: LLMResponse = await self.llm.generate(
            system=self.system_prompt,
            user_message=user_msg,
            max_tokens=2000,
        )

        text = response.text
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]

        try:
            data = json.loads(text.strip())
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"LLM returned invalid JSON. Provider: {self.llm.name}, "
                f"model: {self.llm.model_id}. Parse error: {exc}. "
                f"Raw response (first 500 chars): {text[:500]!r}"
            ) from exc

        try:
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
        except (KeyError, ValueError, TypeError) as exc:
            raise RuntimeError(
                f"LLM response JSON is missing required fields or has invalid values. "
                f"Error: {exc}. Keys received: {list(data.keys())}"
            ) from exc

    @abstractmethod
    def _demo_plan(self, snapshot: ContextSnapshot, profile: UserProfile) -> TradePlan:
        """Rule-based fallback plan — persona-specific."""
        ...

    def _base_plan_params(self, snapshot: ContextSnapshot, profile: UserProfile) -> dict[str, Any]:
        """Common plan calculation shared by all personas."""
        ta = snapshot.technical
        price = ta.get("price", 100.0)
        atr = ta.get("indicators", {}).get("ATR_14", price * 0.03)
        trend = ta.get("trend", "neutral")

        side = OrderSide.BUY if trend in ("uptrend", "neutral") else OrderSide.SELL
        risk_pct = profile.risk_config.risk_per_trade_pct
        portfolio_value = snapshot.portfolio.get("total_value_usd", 10000)
        risk_amount = portfolio_value * (risk_pct / 100)

        supports = ta.get("support_levels", [price * 0.95])
        resistances = ta.get("resistance_levels", [price * 1.05])
        indicators = ta.get("indicators", {})

        return {
            "price": price,
            "atr": atr,
            "trend": trend,
            "side": side,
            "risk_pct": risk_pct,
            "portfolio_value": portfolio_value,
            "risk_amount": risk_amount,
            "supports": supports,
            "resistances": resistances,
            "indicators": indicators,
        }

    def _template_demo_plan(
        self,
        snapshot: ContextSnapshot,
        profile: UserProfile,
        *,
        atr_multiplier: float,
        timeframe: str,
        entries: list[EntryOrder],
        stop: float,
        take_profits: list[TakeProfitLevel],
        thesis: str,
        invalidation: str,
        cancel_conditions: list[str],
        allocation_pct_override: float | None = None,
        allocation_risk_override: float | None = None,
    ) -> TradePlan:
        """Template method for building demo plans — eliminates duplication across agents.

        Handles allocation calculation, R:R computation, and TradePlan construction.
        Each persona overrides ``_demo_plan()`` to compute entries, stop, TPs,
        thesis text, then delegates to this method for the final assembly.
        """
        p = self._base_plan_params(snapshot, profile)
        stop_distance = p["atr"] * atr_multiplier

        # Allocation calculation (common to all agents except researcher)
        if allocation_pct_override is not None:
            allocation_pct = allocation_pct_override
        else:
            position_size = p["risk_amount"] / stop_distance if stop_distance > 0 else 0
            allocation_pct = min(
                (position_size * p["price"] / p["portfolio_value"]) * 100,
                profile.risk_config.max_position_size_pct,
            )

        risk_units = allocation_risk_override if allocation_risk_override is not None else p["risk_pct"]

        # R:R calculation — weighted average entry vs last TP
        if len(entries) == 1:
            avg_entry = entries[0].price
        else:
            total_size = sum(e.size_pct for e in entries)
            avg_entry = sum(e.price * e.size_pct for e in entries) / max(total_size, 1)
        actual_stop_dist = abs(avg_entry - stop)
        last_tp = take_profits[-1].price if take_profits else avg_entry
        rr = abs(last_tp - avg_entry) / actual_stop_dist if actual_stop_dist > 0 else 0

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=snapshot.snapshot_id,
            asset=snapshot.asset,
            side=p["side"],
            timeframe=timeframe,
            allocation_pct=round(allocation_pct, 2),
            allocation_risk_units=round(risk_units, 2),
            entries=entries,
            stop_loss=round(stop, 2),
            take_profits=take_profits,
            expected_rr=round(rr, 2),
            thesis=thesis,
            invalidation=invalidation,
            cancel_conditions=cancel_conditions,
        )
