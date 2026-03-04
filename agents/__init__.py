__all__ = [
    "BaseAgent",
    "ScalperAgent",
    "DayTraderAgent",
    "SwingAgent",
    "ResearcherAgent",
    "InstitutionalAgent",
    "TradePlanAgent",
    "PositionAgent",
    "create_agent",
    "get_agent_class",
]


def __getattr__(name: str):
    """Lazy imports to avoid pulling anthropic/chainlit at module level."""
    if name == "BaseAgent":
        from agents.base import BaseAgent

        return BaseAgent
    if name == "ScalperAgent":
        from agents.scalper_agent import ScalperAgent

        return ScalperAgent
    if name == "DayTraderAgent":
        from agents.day_trader_agent import DayTraderAgent

        return DayTraderAgent
    if name == "SwingAgent":
        from agents.swing_agent import SwingAgent

        return SwingAgent
    if name == "ResearcherAgent":
        from agents.researcher_agent import ResearcherAgent

        return ResearcherAgent
    if name == "InstitutionalAgent":
        from agents.institutional_agent import InstitutionalAgent

        return InstitutionalAgent
    if name == "TradePlanAgent":
        from agents.trade_plan_agent import TradePlanAgent

        return TradePlanAgent
    if name == "PositionAgent":
        from agents.position_agent import PositionAgent

        return PositionAgent
    if name == "create_agent":
        from agents.factory import create_agent

        return create_agent
    if name == "get_agent_class":
        from agents.factory import get_agent_class

        return get_agent_class
    raise AttributeError(f"module 'agents' has no attribute {name!r}")
