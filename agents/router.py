"""Scenario router for agent pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from chat.intent_router import resolve_explicit_intent


@dataclass
class RouteDecision:
    scenario: str
    source: str


# Map explicit intents to pipeline scenarios
_INTENT_TO_SCENARIO = {
    "dashboard": "dashboard",
    "trade_plan": "pre_trade",
    "risk": "risk_overview",
    "feed": "global_feed",
    "market_mood": "sentiment",
    "whale_tracker": "whale_tracker",
    "token_safety": "token_safety",
    "narrative": "narrative",
    "daily_alpha": "daily_alpha",
    "portfolio": "portfolio",
    "analyze": "btc_analysis",
}


class IntentRouter:
    """Map user query to high-level scenario for planner."""

    def route(self, query: str) -> RouteDecision:
        explicit = resolve_explicit_intent(query)
        scenario = _INTENT_TO_SCENARIO.get(explicit or "")
        if scenario:
            return RouteDecision(scenario=scenario, source="explicit")
        return RouteDecision(scenario="dashboard", source="fallback")
