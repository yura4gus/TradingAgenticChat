"""RateXAI Trading Chat Library.

This package exposes the public API for embedding the trading chat
into the RateXAI platform. Import from here rather than from internal modules.

Usage:
    from trading_chat import TradingChatClient, TradingChatConfig

    config = TradingChatConfig(anthropic_api_key="sk-...")
    client = TradingChatClient(config)

    # Run onboarding
    profile = client.create_profile(style="day", risk="balanced", goals=["opportunities"])

    # Get agent for the profile
    agent = client.get_agent(profile)

    # Build context and generate plan
    snapshot = await client.build_snapshot("ETH", profile)
    plan = await agent.generate_plan(snapshot, profile)

    # Get auto-widget dashboard
    dashboard = await client.get_dashboard("ETH")
"""

from trading_chat.client import TradingChatClient
from trading_chat.config import TradingChatConfig
from trading_chat.types import (
    AnalysisConfig,
    Asset,
    BtcAnalysisCard,
    CardMeta,
    ContextSnapshot,
    EntryOrder,
    ExecutionStatus,
    ExperienceLevel,
    FlowPressureCard,
    FlowPressureEntry,
    Hotkeys,
    IndicatorsCard,
    IndicatorValue,
    LevelsCard,
    MarketMoodCard,
    NarrativePulseCard,
    NewsCard,
    OnchainEventCard,
    OrderSide,
    OrderState,
    PortfolioAnalysisCard,
    Position,
    PositionStatus,
    PriceLevel,
    QuickStatsCard,
    RiskConfig,
    RiskManagementDefaults,
    RiskProfile,
    SetupCard,
    SubscriptionTier,
    TakeProfitLevel,
    TokenOnchainCard,
    TradePlan,
    TradingGoal,
    TradingStyle,
    UserGoal,
    UserProfile,
    WhaleTrackerCard,
    WidgetConfig,
)

__all__ = [
    # Client & config
    "TradingChatClient",
    "TradingChatConfig",
    # Core models
    "UserProfile",
    "TradePlan",
    "Position",
    "ContextSnapshot",
    "Asset",
    # Enums
    "TradingStyle",
    "RiskProfile",
    "TradingGoal",
    "UserGoal",
    "ExperienceLevel",
    "SubscriptionTier",
    "OrderSide",
    "PositionStatus",
    "ExecutionStatus",
    # Config models
    "RiskConfig",
    "AnalysisConfig",
    "WidgetConfig",
    "RiskManagementDefaults",
    "Hotkeys",
    # Trade plan parts
    "EntryOrder",
    "TakeProfitLevel",
    "OrderState",
    # Widget cards
    "CardMeta",
    "MarketMoodCard",
    "WhaleTrackerCard",
    "TokenOnchainCard",
    "NarrativePulseCard",
    "PortfolioAnalysisCard",
    "BtcAnalysisCard",
    "QuickStatsCard",
    "FlowPressureCard",
    "FlowPressureEntry",
    "LevelsCard",
    "PriceLevel",
    "IndicatorsCard",
    "IndicatorValue",
    "SetupCard",
    "NewsCard",
    "OnchainEventCard",
]

__version__ = "0.2.0"
