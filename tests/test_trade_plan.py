"""Tests for trade plan generation and widget rendering."""

from agents.trade_plan_agent import TradePlanAgent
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
from widgets.trade_plan_widget import render_trade_plan


def _make_profile() -> UserProfile:
    return UserProfile(
        user_id="test-user",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES, UserGoal.PROTECT],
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


def test_demo_plan_generation():
    agent = TradePlanAgent()
    snapshot = _make_snapshot()
    profile = _make_profile()

    plan = agent._demo_plan(snapshot, profile)

    assert plan.asset == "ETH"
    assert plan.side.value == "buy"  # uptrend -> buy
    assert len(plan.entries) > 0
    assert plan.stop_loss > 0
    assert len(plan.take_profits) == 3
    assert plan.expected_rr > 0
    assert plan.thesis != ""
    assert plan.invalidation != ""
    assert len(plan.cancel_conditions) > 0


def test_plan_respects_risk_limits():
    agent = TradePlanAgent()
    snapshot = _make_snapshot()
    profile = _make_profile()

    plan = agent._demo_plan(snapshot, profile)

    assert plan.allocation_pct <= profile.risk_config.max_position_size_pct


def test_plan_widget_rendering():
    agent = TradePlanAgent()
    snapshot = _make_snapshot()
    profile = _make_profile()

    plan = agent._demo_plan(snapshot, profile)
    widget = render_trade_plan(plan)

    assert "Trade Plan:" in widget
    assert "ETH" in widget
    assert "LONG" in widget
    assert "Stop" in widget
    assert "TP1" in widget
    assert "Thesis" in widget
    assert "Invalidation" in widget
    assert "Ready for execution" in widget


def test_avg_entry_price():
    agent = TradePlanAgent()
    snapshot = _make_snapshot()
    profile = _make_profile()

    plan = agent._demo_plan(snapshot, profile)
    avg = plan.avg_entry_price()

    assert avg > 0
    assert avg == plan.entries[0].price  # single entry
