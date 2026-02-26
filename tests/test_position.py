"""Tests for position management agent."""

from agents.position_agent import PositionAgent
from context.snapshot import ContextSnapshot
from models.position import Position, PositionStatus
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)
from widgets.position_widget import render_position_status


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


def _make_position(entry: float = 3100.0, size: float = 1.0) -> Position:
    return Position(
        position_id="test-pos",
        plan_id="test-plan",
        asset="ETH",
        side="buy",
        status=PositionStatus.OPEN,
        entry_avg=entry,
        size=size,
    )


def _make_snapshot(price: float = 3250.0, trend: str = "uptrend") -> ContextSnapshot:
    return ContextSnapshot(
        asset="ETH",
        technical={
            "price": price,
            "indicators": {"RSI_14": 58.3, "volume_change_pct": 12.5},
            "trend": trend,
        },
        portfolio={"total_exposure_pct": 35.0},
        risk_flags=[],
    )


def test_pnl_calculation_profit():
    agent = PositionAgent()
    position = _make_position(entry=3100.0, size=1.0)
    snapshot = _make_snapshot(price=3250.0)
    profile = _make_profile()

    result = agent.evaluate(position, snapshot, profile)

    assert result.unrealized_pnl == 150.0
    assert result.unrealized_pnl_pct > 0


def test_pnl_calculation_loss():
    agent = PositionAgent()
    position = _make_position(entry=3100.0, size=1.0)
    snapshot = _make_snapshot(price=2900.0)
    profile = _make_profile()

    result = agent.evaluate(position, snapshot, profile)

    assert result.unrealized_pnl == -200.0
    assert result.unrealized_pnl_pct < 0


def test_drawdown_warning():
    agent = PositionAgent()
    position = _make_position(entry=3100.0, size=1.0)
    snapshot = _make_snapshot(price=3000.0)  # ~3.2% loss
    profile = _make_profile()  # max_drawdown_pct = 5%

    result = agent.evaluate(position, snapshot, profile)

    # 3.2% loss > 50% of 5% max drawdown
    assert any("drawdown" in w.lower() for w in result.risk_warnings)


def test_profit_taking_suggestion():
    agent = PositionAgent()
    position = _make_position(entry=3000.0, size=1.0)
    snapshot = _make_snapshot(price=3200.0)  # ~6.7% profit
    profile = _make_profile()

    result = agent.evaluate(position, snapshot, profile)

    assert any("partial profits" in s for s in result.suggestions)


def test_breakeven_stop_suggestion():
    agent = PositionAgent()
    position = _make_position(entry=3000.0, size=1.0)
    snapshot = _make_snapshot(price=3100.0)  # ~3.3% profit
    profile = _make_profile()

    result = agent.evaluate(position, snapshot, profile)

    assert any("breakeven" in s.lower() for s in result.suggestions)


def test_trend_reversal_warning():
    agent = PositionAgent()
    position = _make_position(entry=3100.0, size=1.0)
    snapshot = _make_snapshot(price=3250.0, trend="downtrend")  # buy + downtrend
    profile = _make_profile()

    result = agent.evaluate(position, snapshot, profile)

    assert any("reversed" in s for s in result.suggestions)


def test_position_widget_rendering():
    position = _make_position(entry=3100.0, size=1.0)
    position.current_price = 3250.0
    position.unrealized_pnl = 150.0
    position.unrealized_pnl_pct = 4.84

    widget = render_position_status(position)

    assert "Position:" in widget
    assert "ETH" in widget
    assert "BUY" in widget
    assert "$3,250.00" in widget
    assert "+$150.00" in widget
