__all__ = ["TradePlanAgent", "PositionAgent"]


def __getattr__(name: str):
    """Lazy imports to avoid pulling anthropic/chainlit at module level."""
    if name == "TradePlanAgent":
        from agents.trade_plan_agent import TradePlanAgent

        return TradePlanAgent
    if name == "PositionAgent":
        from agents.position_agent import PositionAgent

        return PositionAgent
    raise AttributeError(f"module 'agents' has no attribute {name!r}")
