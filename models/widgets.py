"""Widget card models — structured data for all widget types.

Each widget type has a Pydantic model matching the spec JSON schemas.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CardMeta(BaseModel):
    """Common metadata for all card types."""

    source_count: int = 0
    updated_ago: str = ""
    confidence: int = 0  # 0-100
    data_source: str = ""  # "llm", "mcp", "demo", "" (unknown/legacy)


# ---------------------------------------------------------------------------
# MARKET_MOOD
# ---------------------------------------------------------------------------


class MoodTrend(BaseModel):
    from_score: int = Field(alias="from")
    to: int
    delta: int

    model_config = {"populate_by_name": True}


class MoodSignal(BaseModel):
    indicator: str
    value: str


class MoodData(BaseModel):
    score: int  # 0-100
    label: str
    emoji: str
    trend_7d: MoodTrend | None = None


class MoodComponents(BaseModel):
    social_sentiment: float = 0
    funding_rate: float = 0
    liquidations_24h: float = 0
    rsi_daily: float = 0
    dominance: float | None = None
    etf_flow_7d: float | None = None


class MarketMoodCard(BaseModel):
    card_type: str = "MARKET_MOOD"
    asset: str
    mood: MoodData
    signals: dict[str, list[MoodSignal]] = Field(default_factory=lambda: {"fear": [], "greed": []})
    components: MoodComponents = Field(default_factory=MoodComponents)
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# WHALE_TRACKER
# ---------------------------------------------------------------------------


class SupplyTier(BaseModel):
    label: str  # "Whales", "Sharks", "Fish", "Shrimp"
    emoji: str
    range_label: str  # ">1M", "100K-1M", etc.
    pct: float


class WhaleTransaction(BaseModel):
    address_short: str
    destination: str
    amount_usd: float
    signal: str  # "Sell signal", "Accumulation", "Watch"
    signal_icon: str  # warning/check/question


class WhaleTrackerCard(BaseModel):
    card_type: str = "WHALE_TRACKER"
    asset: str
    supply_distribution: list[SupplyTier] = Field(default_factory=list)
    net_flow_24h: float = 0
    inflow_24h: float = 0
    outflow_24h: float = 0
    notable_txs: list[WhaleTransaction] = Field(default_factory=list)
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# TOKEN_ONCHAIN (for new/small caps)
# ---------------------------------------------------------------------------


class CreatorInfo(BaseModel):
    address_short: str = ""
    twitter: str = ""
    twitter_followers: int = 0
    team_wallets: int = 0
    team_holdings_pct: float = 0
    last_team_sell_days: int = 0


class BuySellPressure(BaseModel):
    period: str  # "1H", "24H", "7D", "30D"
    buy_pct: float
    sell_pct: float


class TokenOnchainCard(BaseModel):
    card_type: str = "TOKEN_ONCHAIN"
    asset: str
    creator: CreatorInfo = Field(default_factory=CreatorInfo)
    buy_sell_pressure: list[BuySellPressure] = Field(default_factory=list)
    risk_flags: list[dict[str, str]] = Field(default_factory=list)
    safety_score: int = 0  # 0-100
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# NARRATIVE_PULSE
# ---------------------------------------------------------------------------


class SectorMover(BaseModel):
    symbol: str
    change_pct: float
    label: str  # "Leader", "Follow", "Lagging"


class NarrativePulseCard(BaseModel):
    card_type: str = "NARRATIVE_PULSE"
    narrative: str  # "Privacy", "AI", "DeFi", etc.
    catalyst: str
    catalyst_source: str = ""
    catalyst_mentions: int = 0
    sector_movers: list[SectorMover] = Field(default_factory=list)
    pattern: str = ""
    insight: str = ""
    suggested_play: str = ""
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# PORTFOLIO_ANALYSIS
# ---------------------------------------------------------------------------


class PortfolioHolding(BaseModel):
    symbol: str
    allocation_pct: float
    value_usd: float = 0


class RebalanceSuggestion(BaseModel):
    action: str  # "Reduce BTC by 5%", "Add SOL"
    reason: str


class PortfolioAnalysisCard(BaseModel):
    card_type: str = "PORTFOLIO_ANALYSIS"
    total_value_usd: float = 0
    mtd_change_pct: float = 0
    holdings: list[PortfolioHolding] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    rebalance_suggestions: list[RebalanceSuggestion] = Field(default_factory=list)
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# BTC_ANALYSIS (comprehensive CMC-style)
# ---------------------------------------------------------------------------


class KeyLevel(BaseModel):
    price: float
    label: str  # "Fibo 50%", "Psychological", "Daily pivot", etc.
    level_type: str  # "resistance", "support", "current"


class Scenario(BaseModel):
    name: str  # "Base", "Bear", "Bull"
    probability_pct: int
    description: str
    emoji: str = ""


class BtcAnalysisCard(BaseModel):
    card_type: str = "BTC_ANALYSIS"
    asset: str = "BTC"
    current_price: float = 0

    # TLDR
    sentiment_score: float = 0
    dominance_pct: float = 0
    rsi_daily: float = 0

    # Mood
    mood_score: int = 0
    mood_label: str = ""

    # Levels
    key_levels: list[KeyLevel] = Field(default_factory=list)

    # Scenarios
    scenarios: list[Scenario] = Field(default_factory=list)

    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# SETUP (trade setup card for global feed)
# ---------------------------------------------------------------------------


class SetupCard(BaseModel):
    card_type: str = "SETUP"
    asset: str
    side: str  # "BUY" / "SELL"
    thesis_short: str
    entry_price: float = 0
    sl_pct: float = 0
    tp_pct: float = 0
    confidence: int = 0  # 0-100
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# NEWS / ONCHAIN_EVENT / DEX_ALERT (auto-generated event cards)
# ---------------------------------------------------------------------------


class NewsCard(BaseModel):
    card_type: str = "NEWS"
    headline: str
    impact: str = "medium"  # low/medium/high
    assets: list[str] = Field(default_factory=list)
    source: str = ""
    meta: CardMeta = Field(default_factory=CardMeta)


class OnchainEventCard(BaseModel):
    card_type: str = "ONCHAIN_EVENT"
    description: str
    amount_usd: float = 0
    context: str = ""
    asset: str = ""
    meta: CardMeta = Field(default_factory=CardMeta)


class DexAlertCard(BaseModel):
    card_type: str = "DEX_ALERT"
    description: str
    asset: str = ""
    liquidity_change: float = 0
    meta: CardMeta = Field(default_factory=CardMeta)


# ---------------------------------------------------------------------------
# V7.0 CORE FLOW WIDGETS
# ---------------------------------------------------------------------------


# QUICK_STATS — token overview at a glance
class QuickStatsCard(BaseModel):
    card_type: str = "QUICK_STATS"
    asset: str
    price: float = 0
    change_24h_pct: float = 0
    volume_24h: float = 0
    market_cap: float = 0
    ath: float = 0
    ath_change_pct: float = 0
    rank: int = 0
    circulating_supply: float = 0
    fdv: float = 0
    meta: CardMeta = Field(default_factory=CardMeta)


# FLOW_PRESSURE — real-time buy/sell pressure
class FlowPressureEntry(BaseModel):
    timeframe: str  # "5m", "1h", "4h", "24h"
    buy_volume: float = 0
    sell_volume: float = 0
    net_flow: float = 0
    buy_pct: float = 50
    sell_pct: float = 50


class FlowPressureCard(BaseModel):
    card_type: str = "FLOW_PRESSURE"
    asset: str
    overall_bias: str = "neutral"  # "bullish", "bearish", "neutral"
    bias_strength: int = 50  # 0-100
    flows: list[FlowPressureEntry] = Field(default_factory=list)
    large_orders_buy: int = 0
    large_orders_sell: int = 0
    meta: CardMeta = Field(default_factory=CardMeta)


# LEVELS — key support/resistance levels
class PriceLevel(BaseModel):
    price: float
    label: str  # "S1", "S2", "R1", "R2", "Pivot", etc.
    level_type: str  # "support", "resistance", "pivot", "fibo"
    strength: str = "medium"  # "weak", "medium", "strong"
    touches: int = 0
    source: str = ""  # "structure", "fibo", "pivot", "volume_profile"


class LevelsCard(BaseModel):
    card_type: str = "LEVELS"
    asset: str
    current_price: float = 0
    levels: list[PriceLevel] = Field(default_factory=list)
    nearest_support: float = 0
    nearest_resistance: float = 0
    range_pct: float = 0
    meta: CardMeta = Field(default_factory=CardMeta)


# INDICATORS — technical indicator summary
class IndicatorValue(BaseModel):
    name: str  # "RSI(14)", "MACD", "EMA_50", etc.
    value: str
    signal: str = "neutral"  # "bullish", "bearish", "neutral", "overbought", "oversold"
    timeframe: str = ""


class IndicatorsCard(BaseModel):
    card_type: str = "INDICATORS"
    asset: str
    timeframe: str = "1h"
    overall_signal: str = "neutral"  # "strong_buy", "buy", "neutral", "sell", "strong_sell"
    buy_count: int = 0
    sell_count: int = 0
    neutral_count: int = 0
    indicators: list[IndicatorValue] = Field(default_factory=list)
    meta: CardMeta = Field(default_factory=CardMeta)
