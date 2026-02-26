"""Smart auto-configuration engine.

Takes 3 inputs (goal, style, risk_profile) and produces a complete
working configuration: risk limits, analysis params, widget prefs.
The user never enters complex numbers — the system derives everything.
"""

from __future__ import annotations

from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingGoal,
    TradingStyle,
    WidgetConfig,
)

# ---------------------------------------------------------------------------
# Risk config matrices
# Keys: (style, risk_profile)
# ---------------------------------------------------------------------------

_RISK_CONFIGS: dict[tuple[TradingStyle, RiskProfile], RiskConfig] = {
    # Scalp
    (TradingStyle.SCALP, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=0.3,
        max_drawdown_pct=3.0,
        max_daily_trades=10,
        stop_loss_type="fixed",
        trailing_stop=False,
        max_position_size_pct=5.0,
    ),
    (TradingStyle.SCALP, RiskProfile.MODERATE): RiskConfig(
        risk_per_trade_pct=0.5,
        max_drawdown_pct=5.0,
        max_daily_trades=15,
        stop_loss_type="fixed",
        trailing_stop=True,
        max_position_size_pct=8.0,
    ),
    (TradingStyle.SCALP, RiskProfile.AGGRESSIVE): RiskConfig(
        risk_per_trade_pct=1.0,
        max_drawdown_pct=8.0,
        max_daily_trades=25,
        stop_loss_type="fixed",
        trailing_stop=True,
        max_position_size_pct=12.0,
    ),
    # Day
    (TradingStyle.DAY, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=0.5,
        max_drawdown_pct=3.0,
        max_daily_trades=5,
        stop_loss_type="fixed",
        trailing_stop=False,
        max_position_size_pct=8.0,
    ),
    (TradingStyle.DAY, RiskProfile.MODERATE): RiskConfig(
        risk_per_trade_pct=1.0,
        max_drawdown_pct=5.0,
        max_daily_trades=8,
        stop_loss_type="atr",
        trailing_stop=True,
        max_position_size_pct=12.0,
    ),
    (TradingStyle.DAY, RiskProfile.AGGRESSIVE): RiskConfig(
        risk_per_trade_pct=2.0,
        max_drawdown_pct=10.0,
        max_daily_trades=12,
        stop_loss_type="atr",
        trailing_stop=True,
        max_position_size_pct=20.0,
    ),
    # Swing
    (TradingStyle.SWING, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=1.0,
        max_drawdown_pct=5.0,
        max_daily_trades=2,
        stop_loss_type="structure",
        trailing_stop=False,
        max_position_size_pct=10.0,
    ),
    (TradingStyle.SWING, RiskProfile.MODERATE): RiskConfig(
        risk_per_trade_pct=2.0,
        max_drawdown_pct=10.0,
        max_daily_trades=3,
        stop_loss_type="structure",
        trailing_stop=True,
        max_position_size_pct=15.0,
    ),
    (TradingStyle.SWING, RiskProfile.AGGRESSIVE): RiskConfig(
        risk_per_trade_pct=3.0,
        max_drawdown_pct=15.0,
        max_daily_trades=5,
        stop_loss_type="structure",
        trailing_stop=True,
        max_position_size_pct=25.0,
    ),
    # Long-term
    (TradingStyle.LONG, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=2.0,
        max_drawdown_pct=10.0,
        max_daily_trades=1,
        stop_loss_type="percentage",
        trailing_stop=False,
        max_position_size_pct=15.0,
    ),
    (TradingStyle.LONG, RiskProfile.MODERATE): RiskConfig(
        risk_per_trade_pct=3.0,
        max_drawdown_pct=15.0,
        max_daily_trades=1,
        stop_loss_type="percentage",
        trailing_stop=True,
        max_position_size_pct=20.0,
    ),
    (TradingStyle.LONG, RiskProfile.AGGRESSIVE): RiskConfig(
        risk_per_trade_pct=5.0,
        max_drawdown_pct=25.0,
        max_daily_trades=2,
        stop_loss_type="percentage",
        trailing_stop=True,
        max_position_size_pct=35.0,
    ),
}

# ---------------------------------------------------------------------------
# Analysis config by style
# ---------------------------------------------------------------------------

_ANALYSIS_CONFIGS: dict[TradingStyle, AnalysisConfig] = {
    TradingStyle.SCALP: AnalysisConfig(
        default_timeframes=["1m", "5m", "15m"],
        analysis_depth="shallow",
        signal_strictness="relaxed",
        data_priority=["technical", "orderbook", "onchain", "news"],
    ),
    TradingStyle.DAY: AnalysisConfig(
        default_timeframes=["15m", "1h", "4h"],
        analysis_depth="standard",
        signal_strictness="standard",
        data_priority=["technical", "onchain", "orderbook", "news"],
    ),
    TradingStyle.SWING: AnalysisConfig(
        default_timeframes=["4h", "1d", "1w"],
        analysis_depth="deep",
        signal_strictness="strict",
        data_priority=["technical", "onchain", "news", "macro"],
    ),
    TradingStyle.LONG: AnalysisConfig(
        default_timeframes=["1d", "1w", "1M"],
        analysis_depth="deep",
        signal_strictness="strict",
        data_priority=["onchain", "macro", "news", "technical"],
    ),
}

# ---------------------------------------------------------------------------
# Widget config by style + risk
# ---------------------------------------------------------------------------


def _build_widget_config(style: TradingStyle, risk: RiskProfile) -> WidgetConfig:
    return WidgetConfig(
        show_risk_overlay=True,
        show_onchain=style in (TradingStyle.SWING, TradingStyle.LONG),
        compact_mode=style == TradingStyle.SCALP,
        auto_refresh_seconds={
            TradingStyle.SCALP: 5,
            TradingStyle.DAY: 15,
            TradingStyle.SWING: 60,
            TradingStyle.LONG: 300,
        }[style],
        default_chart_type="candlestick",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_auto_config(
    goal: TradingGoal,
    style: TradingStyle,
    risk_profile: RiskProfile,
) -> tuple[RiskConfig, AnalysisConfig, WidgetConfig]:
    """Derive full configuration from 3 user inputs.

    Returns (risk_config, analysis_config, widget_config).
    """
    risk_config = _RISK_CONFIGS[(style, risk_profile)]
    analysis_config = _ANALYSIS_CONFIGS[style]
    widget_config = _build_widget_config(style, risk_profile)

    # Goal-specific adjustments
    if goal == TradingGoal.RESEARCH:
        # Research mode: no actual trading limits matter, deeper analysis
        risk_config = risk_config.model_copy(
            update={"max_daily_trades": 0, "risk_per_trade_pct": 0.0}
        )
        analysis_config = analysis_config.model_copy(update={"analysis_depth": "deep"})

    if goal == TradingGoal.HEDGING:
        # Hedging: tighter stops, always show risk overlay
        risk_config = risk_config.model_copy(
            update={"stop_loss_type": "fixed", "trailing_stop": False}
        )

    return risk_config, analysis_config, widget_config
