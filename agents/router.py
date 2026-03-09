"""Scenario router for agent pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from chat.intent_router import resolve_explicit_intent


@dataclass
class RouteDecision:
    scenario: str
    source: str


class IntentRouter:
    """Map user query to high-level scenario for planner."""

    def route(self, query: str) -> RouteDecision:
        explicit = resolve_explicit_intent(query)
        if explicit == "dashboard":
            return RouteDecision(scenario="dashboard", source="explicit")
        if explicit == "trade_plan":
            return RouteDecision(scenario="pre_trade", source="explicit")
        if explicit == "risk":
            return RouteDecision(scenario="risk_overview", source="explicit")
        if explicit == "feed":
            return RouteDecision(scenario="global_feed", source="explicit")

        return RouteDecision(scenario="dashboard", source="fallback")
