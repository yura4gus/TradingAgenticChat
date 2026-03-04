"""Smart auto-configuration engine.

Takes onboarding inputs and produces a complete working configuration:
risk limits, analysis params, widget prefs, and RM defaults.

Supports both old 3-field style and new 5-screen style.
"""

from __future__ import annotations

from models.user_profile import (
    AnalysisConfig,
    Hotkeys,
    RiskConfig,
    RiskManagementDefaults,
    RiskProfile,
    TradingGoal,
    TradingStyle,
    WidgetConfig,
)

# ---------------------------------------------------------------------------
# Normalize aliases
# ---------------------------------------------------------------------------

_STYLE_NORMALIZE: dict[TradingStyle, TradingStyle] = {
    TradingStyle.INTRADAY: TradingStyle.DAY,
    TradingStyle.POSITION: TradingStyle.LONG,
}

_RISK_NORMALIZE: dict[RiskProfile, RiskProfile] = {
    RiskProfile.MODERATE: RiskProfile.BALANCED,
}


def _norm_style(s: TradingStyle) -> TradingStyle:
    return _STYLE_NORMALIZE.get(s, s)


def _norm_risk(r: RiskProfile) -> RiskProfile:
    return _RISK_NORMALIZE.get(r, r)


# ---------------------------------------------------------------------------
# Risk config matrices
# Keys: (normalized_style, normalized_risk_profile)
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
    (TradingStyle.SCALP, RiskProfile.BALANCED): RiskConfig(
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
    # Day / Intraday
    (TradingStyle.DAY, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=0.5,
        max_drawdown_pct=3.0,
        max_daily_trades=5,
        stop_loss_type="fixed",
        trailing_stop=False,
        max_position_size_pct=8.0,
    ),
    (TradingStyle.DAY, RiskProfile.BALANCED): RiskConfig(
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
    (TradingStyle.SWING, RiskProfile.BALANCED): RiskConfig(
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
    # Long / Position
    (TradingStyle.LONG, RiskProfile.CONSERVATIVE): RiskConfig(
        risk_per_trade_pct=2.0,
        max_drawdown_pct=10.0,
        max_daily_trades=1,
        stop_loss_type="percentage",
        trailing_stop=False,
        max_position_size_pct=15.0,
    ),
    (TradingStyle.LONG, RiskProfile.BALANCED): RiskConfig(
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
# RM defaults by (style, risk)
# ---------------------------------------------------------------------------

_RM_DEFAULTS: dict[tuple[TradingStyle, RiskProfile], RiskManagementDefaults] = {
    # Scalp
    (TradingStyle.SCALP, RiskProfile.CONSERVATIVE): RiskManagementDefaults(
        position_size_pct=5,
        default_sl_pct=3,
        default_tp_pct=6,
        max_slippage_pct=1.0,
        max_order_wait_minutes=5,
        max_position_age_days=1,
    ),
    (TradingStyle.SCALP, RiskProfile.BALANCED): RiskManagementDefaults(
        position_size_pct=8,
        default_sl_pct=5,
        default_tp_pct=10,
        max_slippage_pct=1.5,
        max_order_wait_minutes=5,
        max_position_age_days=1,
    ),
    (TradingStyle.SCALP, RiskProfile.AGGRESSIVE): RiskManagementDefaults(
        position_size_pct=15,
        default_sl_pct=8,
        default_tp_pct=16,
        max_slippage_pct=2.0,
        max_order_wait_minutes=3,
        max_position_age_days=1,
    ),
    # Day
    (TradingStyle.DAY, RiskProfile.CONSERVATIVE): RiskManagementDefaults(
        position_size_pct=8,
        default_sl_pct=5,
        default_tp_pct=10,
        max_slippage_pct=1.0,
        max_order_wait_minutes=30,
        max_position_age_days=1,
    ),
    (TradingStyle.DAY, RiskProfile.BALANCED): RiskManagementDefaults(
        position_size_pct=10,
        default_sl_pct=5,
        default_tp_pct=15,
        max_slippage_pct=1.5,
        max_order_wait_minutes=30,
        max_position_age_days=1,
    ),
    (TradingStyle.DAY, RiskProfile.AGGRESSIVE): RiskManagementDefaults(
        position_size_pct=20,
        default_sl_pct=10,
        default_tp_pct=20,
        max_slippage_pct=2.0,
        max_order_wait_minutes=15,
        max_position_age_days=1,
    ),
    # Swing
    (TradingStyle.SWING, RiskProfile.CONSERVATIVE): RiskManagementDefaults(
        position_size_pct=10,
        default_sl_pct=5,
        default_tp_pct=15,
        max_slippage_pct=1.0,
        max_order_wait_minutes=120,
        max_position_age_days=14,
    ),
    (TradingStyle.SWING, RiskProfile.BALANCED): RiskManagementDefaults(
        position_size_pct=15,
        default_sl_pct=8,
        default_tp_pct=20,
        max_slippage_pct=1.5,
        max_order_wait_minutes=120,
        max_position_age_days=14,
    ),
    (TradingStyle.SWING, RiskProfile.AGGRESSIVE): RiskManagementDefaults(
        position_size_pct=25,
        default_sl_pct=15,
        default_tp_pct=30,
        max_slippage_pct=2.0,
        max_order_wait_minutes=60,
        max_position_age_days=14,
    ),
    # Long/Position
    (TradingStyle.LONG, RiskProfile.CONSERVATIVE): RiskManagementDefaults(
        position_size_pct=15,
        default_sl_pct=10,
        default_tp_pct=25,
        max_slippage_pct=1.5,
        max_order_wait_minutes=720,
        max_position_age_days=90,
    ),
    (TradingStyle.LONG, RiskProfile.BALANCED): RiskManagementDefaults(
        position_size_pct=20,
        default_sl_pct=15,
        default_tp_pct=35,
        max_slippage_pct=2.0,
        max_order_wait_minutes=720,
        max_position_age_days=90,
    ),
    (TradingStyle.LONG, RiskProfile.AGGRESSIVE): RiskManagementDefaults(
        position_size_pct=35,
        default_sl_pct=20,
        default_tp_pct=50,
        max_slippage_pct=3.0,
        max_order_wait_minutes=1440,
        max_position_age_days=180,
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
    """Derive full configuration from user inputs.

    Returns (risk_config, analysis_config, widget_config).
    Handles style/risk aliases (intraday->day, position->long, moderate->balanced).
    """
    ns = _norm_style(style)
    nr = _norm_risk(risk_profile)

    risk_config = _RISK_CONFIGS[(ns, nr)]
    analysis_config = _ANALYSIS_CONFIGS[ns]
    widget_config = _build_widget_config(ns, nr)

    # Goal-specific adjustments
    if goal == TradingGoal.RESEARCH:
        risk_config = risk_config.model_copy(
            update={"max_daily_trades": 0, "risk_per_trade_pct": 0.0}
        )
        analysis_config = analysis_config.model_copy(update={"analysis_depth": "deep"})

    if goal == TradingGoal.HEDGING:
        risk_config = risk_config.model_copy(
            update={"stop_loss_type": "fixed", "trailing_stop": False}
        )

    return risk_config, analysis_config, widget_config


def build_rm_defaults(
    style: TradingStyle,
    risk_profile: RiskProfile,
) -> RiskManagementDefaults:
    """Build default RM settings for the slider screen (screen 5)."""
    ns = _norm_style(style)
    nr = _norm_risk(risk_profile)
    return _RM_DEFAULTS[(ns, nr)]


def build_hotkeys(style: TradingStyle) -> Hotkeys | None:
    """Build default hotkeys — only for scalpers."""
    if _norm_style(style) == TradingStyle.SCALP:
        return Hotkeys()
    return None
