"""Tests for V7.0 agent personas and factory."""

from agents.day_trader_agent import DayTraderAgent
from agents.factory import create_agent, get_agent_class
from agents.institutional_agent import InstitutionalAgent
from agents.researcher_agent import ResearcherAgent
from agents.scalper_agent import ScalperAgent
from agents.swing_agent import SwingAgent
from context.snapshot import ContextSnapshot
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


def _make_profile(
    style: TradingStyle = TradingStyle.DAY,
    goals: list[UserGoal] | None = None,
) -> UserProfile:
    return UserProfile(
        user_id="test-user",
        style=style,
        risk_profile=RiskProfile.BALANCED,
        goals=goals or [UserGoal.OPPORTUNITIES],
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["15m", "1h", "4h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical", "onchain", "orderbook", "news"],
        ),
        widget_config=WidgetConfig(),
    )


def _make_snapshot(asset: str = "ETH") -> ContextSnapshot:
    return ContextSnapshot(
        asset=asset,
        technical={
            "price": 3250.0,
            "support_levels": [3100.0, 2950.0, 2800.0],
            "resistance_levels": [3400.0, 3600.0, 3800.0],
            "indicators": {
                "RSI_14": 58.3,
                "MACD_signal": "bullish_cross",
                "ATR_14": 85.0,
            },
            "trend": "uptrend",
        },
        portfolio={
            "total_value_usd": 10000.0,
            "available_risk_pct": 8.5,
        },
    )


# ---------------------------------------------------------------------------
# Agent persona tests
# ---------------------------------------------------------------------------


def test_scalper_agent_demo_plan():
    agent = ScalperAgent()
    plan = agent._demo_plan(_make_snapshot(), _make_profile(TradingStyle.SCALP))
    assert plan.asset == "ETH"
    assert plan.timeframe == "15m"
    assert len(plan.entries) == 1
    assert len(plan.take_profits) == 3
    assert "Scalp" in plan.thesis


def test_day_trader_agent_demo_plan():
    agent = DayTraderAgent()
    plan = agent._demo_plan(_make_snapshot(), _make_profile(TradingStyle.DAY))
    assert plan.asset == "ETH"
    assert len(plan.entries) == 1
    assert len(plan.take_profits) == 3
    assert plan.expected_rr > 0


def test_swing_agent_demo_plan():
    agent = SwingAgent()
    plan = agent._demo_plan(_make_snapshot(), _make_profile(TradingStyle.SWING))
    assert plan.asset == "ETH"
    assert plan.timeframe == "1d"
    assert len(plan.entries) == 2  # Staged entries
    assert len(plan.take_profits) == 3


def test_researcher_agent_demo_plan():
    agent = ResearcherAgent()
    plan = agent._demo_plan(_make_snapshot(), _make_profile(TradingStyle.SWING))
    assert plan.asset == "ETH"
    assert plan.allocation_pct == 0.0  # Research only
    assert "RESEARCH ONLY" in plan.thesis


def test_institutional_agent_demo_plan():
    agent = InstitutionalAgent()
    plan = agent._demo_plan(_make_snapshot(), _make_profile(TradingStyle.LONG))
    assert plan.asset == "ETH"
    assert plan.timeframe == "1M"
    assert len(plan.entries) == 3  # 3-tranche DCA
    assert len(plan.take_profits) == 3


# ---------------------------------------------------------------------------
# Agent factory tests
# ---------------------------------------------------------------------------


def test_factory_scalp_style():
    profile = _make_profile(TradingStyle.SCALP)
    agent = create_agent(profile)
    assert isinstance(agent, ScalperAgent)


def test_factory_day_style():
    profile = _make_profile(TradingStyle.DAY)
    agent = create_agent(profile)
    assert isinstance(agent, DayTraderAgent)


def test_factory_intraday_alias():
    profile = _make_profile(TradingStyle.INTRADAY)
    agent = create_agent(profile)
    assert isinstance(agent, DayTraderAgent)


def test_factory_swing_style():
    profile = _make_profile(TradingStyle.SWING)
    agent = create_agent(profile)
    assert isinstance(agent, SwingAgent)


def test_factory_long_style():
    profile = _make_profile(TradingStyle.LONG)
    agent = create_agent(profile)
    assert isinstance(agent, InstitutionalAgent)


def test_factory_position_alias():
    profile = _make_profile(TradingStyle.POSITION)
    agent = create_agent(profile)
    assert isinstance(agent, InstitutionalAgent)


def test_factory_research_goals():
    profile = _make_profile(
        TradingStyle.SWING,
        goals=[UserGoal.LEARN, UserGoal.NARRATIVES],
    )
    agent = create_agent(profile)
    assert isinstance(agent, ResearcherAgent)


def test_factory_mixed_goals_not_research():
    profile = _make_profile(
        TradingStyle.SWING,
        goals=[UserGoal.LEARN, UserGoal.OPPORTUNITIES],
    )
    agent = create_agent(profile)
    assert isinstance(agent, SwingAgent)  # Not pure research


def test_get_agent_class():
    assert get_agent_class(TradingStyle.SCALP) == ScalperAgent
    assert get_agent_class(TradingStyle.DAY) == DayTraderAgent
    assert get_agent_class(TradingStyle.SWING) == SwingAgent
    assert get_agent_class(TradingStyle.LONG) == InstitutionalAgent


# ---------------------------------------------------------------------------
# Agent persona name and horizon
# ---------------------------------------------------------------------------


def test_persona_attributes():
    assert ScalperAgent.persona_name == "Scalper Agent"
    assert ScalperAgent.horizon == "2h-24h"
    assert DayTraderAgent.persona_name == "Day Trader Agent"
    assert SwingAgent.horizon == "1-4 weeks"
    assert ResearcherAgent.horizon == "Analysis-only (no execution)"
    assert InstitutionalAgent.horizon == "3-12 months"
