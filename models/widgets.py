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
    signals: dict[str, list[MoodSignal]] = Field(
        default_factory=lambda: {"fear": [], "greed": []}
    )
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
