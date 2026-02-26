"""Tests for the smart onboarding auto-configuration engine."""

import pytest

from models.user_profile import RiskProfile, TradingGoal, TradingStyle
from onboarding.auto_config import build_auto_config


@pytest.mark.parametrize(
    "style,risk,expected_risk_per_trade",
    [
        (TradingStyle.SCALP, RiskProfile.CONSERVATIVE, 0.3),
        (TradingStyle.SCALP, RiskProfile.AGGRESSIVE, 1.0),
        (TradingStyle.DAY, RiskProfile.MODERATE, 1.0),
        (TradingStyle.SWING, RiskProfile.MODERATE, 2.0),
        (TradingStyle.LONG, RiskProfile.AGGRESSIVE, 5.0),
    ],
)
def test_risk_config_by_style_and_profile(style, risk, expected_risk_per_trade):
    risk_config, _, _ = build_auto_config(TradingGoal.TRADING, style, risk)
    assert risk_config.risk_per_trade_pct == expected_risk_per_trade


def test_scalp_has_short_timeframes():
    _, analysis, _ = build_auto_config(
        TradingGoal.TRADING, TradingStyle.SCALP, RiskProfile.MODERATE
    )
    assert "1m" in analysis.default_timeframes
    assert "5m" in analysis.default_timeframes


def test_long_has_long_timeframes():
    _, analysis, _ = build_auto_config(
        TradingGoal.INVESTING, TradingStyle.LONG, RiskProfile.CONSERVATIVE
    )
    assert "1d" in analysis.default_timeframes
    assert "1w" in analysis.default_timeframes


def test_research_goal_disables_trading():
    risk_config, analysis, _ = build_auto_config(
        TradingGoal.RESEARCH, TradingStyle.DAY, RiskProfile.MODERATE
    )
    assert risk_config.risk_per_trade_pct == 0.0
    assert risk_config.max_daily_trades == 0
    assert analysis.analysis_depth == "deep"


def test_hedging_uses_fixed_stops():
    risk_config, _, _ = build_auto_config(
        TradingGoal.HEDGING, TradingStyle.SWING, RiskProfile.MODERATE
    )
    assert risk_config.stop_loss_type == "fixed"
    assert risk_config.trailing_stop is False


def test_widget_config_compact_for_scalp():
    _, _, widget = build_auto_config(
        TradingGoal.TRADING, TradingStyle.SCALP, RiskProfile.MODERATE
    )
    assert widget.compact_mode is True
    assert widget.auto_refresh_seconds == 5


def test_widget_config_slow_refresh_for_long():
    _, _, widget = build_auto_config(
        TradingGoal.INVESTING, TradingStyle.LONG, RiskProfile.CONSERVATIVE
    )
    assert widget.compact_mode is False
    assert widget.auto_refresh_seconds == 300


def test_all_style_risk_combinations_covered():
    """Ensure every (style, risk_profile) combination produces a valid config."""
    for style in TradingStyle:
        for risk in RiskProfile:
            for goal in TradingGoal:
                risk_config, analysis, widget = build_auto_config(goal, style, risk)
                assert risk_config is not None
                assert analysis is not None
                assert widget is not None
                assert len(analysis.default_timeframes) > 0
                assert risk_config.max_position_size_pct > 0 or goal == TradingGoal.RESEARCH
