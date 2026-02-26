from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class TradingGoal(str, Enum):
    TRADING = "trading"
    INVESTING = "investing"
    HEDGING = "hedging"
    RESEARCH = "research"


class TradingStyle(str, Enum):
    SCALP = "scalp"
    DAY = "day"
    SWING = "swing"
    LONG = "long"


class RiskProfile(str, Enum):
    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"


class RiskConfig(BaseModel):
    """Auto-generated risk management configuration."""

    risk_per_trade_pct: float = Field(description="Max risk per trade as % of portfolio")
    max_drawdown_pct: float = Field(description="Max total drawdown as % of portfolio")
    max_daily_trades: int = Field(description="Max trades per day")
    stop_loss_type: str = Field(description="Default stop-loss strategy")
    trailing_stop: bool = Field(description="Whether trailing stop is enabled by default")
    max_position_size_pct: float = Field(description="Max single position as % of portfolio")


class AnalysisConfig(BaseModel):
    """Auto-generated analysis configuration."""

    default_timeframes: list[str] = Field(description="Default chart timeframes")
    analysis_depth: str = Field(description="How deep the analysis goes: shallow/standard/deep")
    signal_strictness: str = Field(description="Signal quality threshold: relaxed/standard/strict")
    data_priority: list[str] = Field(description="Priority order of data sources")


class WidgetConfig(BaseModel):
    """Auto-generated widget/display configuration."""

    show_risk_overlay: bool = True
    show_onchain: bool = True
    compact_mode: bool = False
    auto_refresh_seconds: int = 30
    default_chart_type: str = "candlestick"


class UserProfile(BaseModel):
    """Complete user profile built from onboarding."""

    user_id: str
    goal: TradingGoal
    style: TradingStyle
    risk_profile: RiskProfile
    risk_config: RiskConfig
    analysis_config: AnalysisConfig
    widget_config: WidgetConfig
    onboarded: bool = True
