"""Agent factory — selects the right persona based on user profile.

Maps TradingStyle → Agent persona:
  SCALP       → ScalperAgent
  DAY/INTRADAY→ DayTraderAgent
  SWING       → SwingAgent
  LONG/POSITION→ InstitutionalAgent

Special case: UserGoal includes LEARN or NARRATIVES → ResearcherAgent
"""

from __future__ import annotations

from agents.base import BaseAgent
from agents.scalper_agent import ScalperAgent
from agents.day_trader_agent import DayTraderAgent
from agents.swing_agent import SwingAgent
from agents.researcher_agent import ResearcherAgent
from agents.institutional_agent import InstitutionalAgent
from llm.provider import LLMProvider
from models.user_profile import TradingStyle, UserGoal, UserProfile


_STYLE_TO_AGENT: dict[TradingStyle, type[BaseAgent]] = {
    TradingStyle.SCALP: ScalperAgent,
    TradingStyle.DAY: DayTraderAgent,
    TradingStyle.INTRADAY: DayTraderAgent,
    TradingStyle.SWING: SwingAgent,
    TradingStyle.LONG: InstitutionalAgent,
    TradingStyle.POSITION: InstitutionalAgent,
}


def create_agent(
    profile: UserProfile,
    llm: LLMProvider | None = None,
    api_key: str = "",
) -> BaseAgent:
    """Create the appropriate agent persona for the given user profile.

    Args:
        profile: User profile to select persona from.
        llm: LLM provider instance (preferred).
        api_key: Legacy Anthropic API key fallback.

    Selection logic:
    1. If user goals include LEARN or NARRATIVES (research-focused) → ResearcherAgent
    2. Otherwise map by trading style
    """
    # Check for research-focused goals
    research_goals = {UserGoal.LEARN, UserGoal.NARRATIVES}
    if profile.goals and set(profile.goals).issubset(research_goals):
        return ResearcherAgent(llm=llm, api_key=api_key)

    agent_cls = _STYLE_TO_AGENT.get(profile.style, DayTraderAgent)
    return agent_cls(llm=llm, api_key=api_key)


def get_agent_class(style: TradingStyle) -> type[BaseAgent]:
    """Get agent class for a given trading style (without instantiation)."""
    return _STYLE_TO_AGENT.get(style, DayTraderAgent)
