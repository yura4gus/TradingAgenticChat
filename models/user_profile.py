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
    INTRADAY = "intraday"
    SWING = "swing"
    LONG = "long"
    POSITION = "position"


class RiskProfile(str, Enum):
    CONSERVATIVE = "conservative"
    BALANCED = "balanced"
    AGGRESSIVE = "aggressive"
    # Backward-compat alias
    MODERATE = "moderate"


class UserGoal(str, Enum):
    """Multi-select goals from onboarding screen 4."""

    PROTECT = "protect"
    OPPORTUNITIES = "opportunities"
    EXECUTE = "execute"
    NARRATIVES = "narratives"
    LEARN = "learn"


class ExperienceLevel(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class SubscriptionTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ELITE = "elite"


class RiskManagementDefaults(BaseModel):
    """User-adjustable risk management defaults (onboarding screen 5)."""

    position_size_pct: float = Field(default=10.0, ge=1, le=100)
    default_sl_pct: float = Field(default=5.0, ge=1, le=50)
    default_tp_pct: float = Field(default=15.0, ge=1, le=100)
    max_slippage_pct: float = Field(default=1.5, ge=0.1, le=10)
    max_order_wait_minutes: int = Field(default=30, ge=1, le=1440)
    max_position_age_days: int = Field(default=7, ge=1, le=365)
    auto_close_unfilled: bool = True
    auto_close_stale: bool = True


class Hotkeys(BaseModel):
    """Optional hotkeys for scalpers."""

    double_position: str = "+"
    halve_position: str = "-"
    close_all: str = "Escape"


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
    """Complete user profile built from the 5-screen onboarding."""

    user_id: str
    created_at: str = ""

    # Screen 2: Risk profile
    risk_profile: RiskProfile

    # Screen 3: Trading style
    style: TradingStyle

    # Screen 4: Goals (multi-select)
    goals: list[UserGoal] = Field(default_factory=list)

    # Derived experience level
    experience_level: ExperienceLevel = ExperienceLevel.INTERMEDIATE

    # Screen 5: Risk management defaults (user-adjustable sliders)
    rm_defaults: RiskManagementDefaults = Field(default_factory=RiskManagementDefaults)

    # Auto-generated configs
    risk_config: RiskConfig
    analysis_config: AnalysisConfig
    widget_config: WidgetConfig

    # Preferences
    preferred_assets: list[str] = Field(default_factory=lambda: ["BTC", "ETH", "SOL"])
    preferred_topics: list[str] = Field(default_factory=list)
    language: str = "en"
    timezone: str = "UTC"

    # Monetization
    credits_balance: int = 1000
    subscription_tier: SubscriptionTier = SubscriptionTier.FREE
    deposit_amount_usd: float = 0.0

    # Optional hotkeys (for scalpers)
    hotkeys: Hotkeys | None = None

    onboarded: bool = True

    # Backward-compat: expose a single "goal" derived from goals list
    @property
    def goal(self) -> TradingGoal:
        """Derive the primary trading goal from the goals list."""
        goal_map = {
            UserGoal.EXECUTE: TradingGoal.TRADING,
            UserGoal.OPPORTUNITIES: TradingGoal.TRADING,
            UserGoal.PROTECT: TradingGoal.HEDGING,
            UserGoal.NARRATIVES: TradingGoal.RESEARCH,
            UserGoal.LEARN: TradingGoal.RESEARCH,
        }
        for g in self.goals:
            if g in goal_map:
                return goal_map[g]
        return TradingGoal.TRADING
