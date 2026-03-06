/**
 * TypeScript type definitions for all RateXAI widget data models.
 *
 * These types mirror the Python Pydantic models in models/widgets.py.
 * Keep them in sync when adding new widget types.
 *
 * Convention:
 *   - Python snake_case → TypeScript camelCase
 *   - Python model name → TypeScript interface with same name
 *   - Enums → union literal types
 */

// ─── Common ──────────────────────────────────────────────────────────────

export interface CardMeta {
  sourceCount: number;
  updatedAgo: string;
  confidence: number; // 0-100
}

// ─── Widget Types ────────────────────────────────────────────────────────

export type WidgetType =
  | "MARKET_MOOD"
  | "WHALE_TRACKER"
  | "TOKEN_ONCHAIN"
  | "NARRATIVE_PULSE"
  | "PORTFOLIO_ANALYSIS"
  | "BTC_ANALYSIS"
  | "QUICK_STATS"
  | "FLOW_PRESSURE"
  | "LEVELS"
  | "INDICATORS"
  | "SETUP"
  | "POSITION_STATUS"
  | "NEWS"
  | "ONCHAIN_EVENT"
  | "DEX_ALERT"
  | "TRADE_RECEIPT"
  | "RISK_WARNING"
  | "COMPARE"
  | "DECISION_TRACE"
  | "PROFILE_UPDATE"
  | "ORDERS_STATUS"
  | "IDEA_CARD"
  | "CONFIRM";

// ─── MARKET_MOOD ─────────────────────────────────────────────────────────

export interface MoodTrend {
  from: number;
  to: number;
  delta: number;
}

export interface MoodSignal {
  indicator: string;
  value: string;
}

export interface MoodData {
  score: number; // 0-100
  label: string;
  emoji: string;
  trend7d?: MoodTrend;
}

export interface MoodComponents {
  socialSentiment: number;
  fundingRate: number;
  liquidations24h: number;
  rsiDaily: number;
  dominance?: number;
  etfFlow7d?: number;
}

export interface MarketMoodCard {
  cardType: "MARKET_MOOD";
  asset: string;
  mood: MoodData;
  signals: Record<string, MoodSignal[]>;
  components: MoodComponents;
  meta: CardMeta;
}

// ─── WHALE_TRACKER ───────────────────────────────────────────────────────

export interface SupplyTier {
  label: string;
  emoji: string;
  rangeLabel: string;
  pct: number;
}

export interface WhaleTransaction {
  addressShort: string;
  destination: string;
  amountUsd: number;
  signal: string;
  signalIcon: string;
}

export interface WhaleTrackerCard {
  cardType: "WHALE_TRACKER";
  asset: string;
  supplyDistribution: SupplyTier[];
  netFlow24h: number;
  inflow24h: number;
  outflow24h: number;
  notableTxs: WhaleTransaction[];
  meta: CardMeta;
}

// ─── TOKEN_ONCHAIN ───────────────────────────────────────────────────────

export interface CreatorInfo {
  addressShort: string;
  twitter: string;
  twitterFollowers: number;
  teamWallets: number;
  teamHoldingsPct: number;
  lastTeamSellDays: number;
}

export interface BuySellPressure {
  period: string;
  buyPct: number;
  sellPct: number;
}

export interface RiskFlag {
  icon: string;
  text: string;
}

export interface TokenOnchainCard {
  cardType: "TOKEN_ONCHAIN";
  asset: string;
  creator: CreatorInfo;
  buySellPressure: BuySellPressure[];
  riskFlags: RiskFlag[];
  safetyScore: number; // 0-100
  meta: CardMeta;
}

// ─── NARRATIVE_PULSE ─────────────────────────────────────────────────────

export interface SectorMover {
  symbol: string;
  changePct: number;
  label: string;
}

export interface NarrativePulseCard {
  cardType: "NARRATIVE_PULSE";
  narrative: string;
  catalyst: string;
  catalystSource: string;
  catalystMentions: number;
  sectorMovers: SectorMover[];
  pattern: string;
  insight: string;
  suggestedPlay: string;
  meta: CardMeta;
}

// ─── PORTFOLIO_ANALYSIS ──────────────────────────────────────────────────

export interface PortfolioHolding {
  symbol: string;
  allocationPct: number;
  valueUsd: number;
}

export interface RebalanceSuggestion {
  action: string;
  reason: string;
}

export interface PortfolioAnalysisCard {
  cardType: "PORTFOLIO_ANALYSIS";
  totalValueUsd: number;
  mtdChangePct: number;
  holdings: PortfolioHolding[];
  riskNotes: string[];
  rebalanceSuggestions: RebalanceSuggestion[];
  meta: CardMeta;
}

// ─── BTC_ANALYSIS ────────────────────────────────────────────────────────

export interface KeyLevel {
  price: number;
  label: string;
  levelType: "resistance" | "support" | "current";
}

export interface Scenario {
  name: string;
  probabilityPct: number;
  description: string;
  emoji: string;
}

export interface BtcAnalysisCard {
  cardType: "BTC_ANALYSIS";
  asset: string;
  currentPrice: number;
  sentimentScore: number;
  dominancePct: number;
  rsiDaily: number;
  moodScore: number;
  moodLabel: string;
  keyLevels: KeyLevel[];
  scenarios: Scenario[];
  meta: CardMeta;
}

// ─── QUICK_STATS ─────────────────────────────────────────────────────────

export interface QuickStatsCard {
  cardType: "QUICK_STATS";
  asset: string;
  price: number;
  change24hPct: number;
  volume24h: number;
  marketCap: number;
  ath: number;
  athChangePct: number;
  rank: number;
  circulatingSupply: number;
  fdv: number;
  meta: CardMeta;
}

// ─── FLOW_PRESSURE ───────────────────────────────────────────────────────

export interface FlowPressureEntry {
  timeframe: string;
  buyVolume: number;
  sellVolume: number;
  netFlow: number;
  buyPct: number;
  sellPct: number;
}

export interface FlowPressureCard {
  cardType: "FLOW_PRESSURE";
  asset: string;
  overallBias: "bullish" | "bearish" | "neutral";
  biasStrength: number;
  flows: FlowPressureEntry[];
  largeOrdersBuy: number;
  largeOrdersSell: number;
  meta: CardMeta;
}

// ─── LEVELS ──────────────────────────────────────────────────────────────

export interface PriceLevel {
  price: number;
  label: string;
  levelType: string;
  strength: "weak" | "medium" | "strong";
  touches: number;
  source: string;
}

export interface LevelsCard {
  cardType: "LEVELS";
  asset: string;
  currentPrice: number;
  levels: PriceLevel[];
  nearestSupport: number;
  nearestResistance: number;
  rangePct: number;
  meta: CardMeta;
}

// ─── INDICATORS ──────────────────────────────────────────────────────────

export type IndicatorSignal =
  | "bullish"
  | "bearish"
  | "neutral"
  | "overbought"
  | "oversold";

export interface IndicatorValue {
  name: string;
  value: string;
  signal: IndicatorSignal;
  timeframe: string;
}

export type OverallSignal =
  | "strong_buy"
  | "buy"
  | "neutral"
  | "sell"
  | "strong_sell";

export interface IndicatorsCard {
  cardType: "INDICATORS";
  asset: string;
  timeframe: string;
  overallSignal: OverallSignal;
  buyCount: number;
  sellCount: number;
  neutralCount: number;
  indicators: IndicatorValue[];
  meta: CardMeta;
}

// ─── SETUP (Trade Plan) ─────────────────────────────────────────────────

export type OrderSide = "buy" | "sell";

export interface EntryOrder {
  price: number;
  sizePct: number;
  orderType: string;
}

export interface TakeProfitLevel {
  price: number;
  closePct: number;
  label: string;
}

export interface TradePlan {
  planId: string;
  asset: string;
  side: OrderSide;
  timeframe: string;
  allocationPct: number;
  allocationRiskUnits: number;
  entries: EntryOrder[];
  stopLoss: number;
  takeProfits: TakeProfitLevel[];
  expectedRr: number;
  thesis: string;
  invalidation: string;
  cancelConditions: string[];
  snapshotId: string;
}

// ─── POSITION ────────────────────────────────────────────────────────────

export type ExecutionStatus =
  | "accepted"
  | "placed"
  | "partially_filled"
  | "filled"
  | "cancelled"
  | "error";

export type PositionStatus =
  | "pending"
  | "open"
  | "partial_exit"
  | "closed"
  | "stopped"
  | "cancelled";

export interface OrderState {
  orderId: string;
  orderType: string;
  price: number;
  status: ExecutionStatus;
  filledQty: number;
  errorReason?: string;
}

export interface Position {
  positionId: string;
  planId: string;
  asset: string;
  side: string;
  status: PositionStatus;
  entryAvg: number;
  currentPrice: number;
  size: number;
  unrealizedPnl: number;
  unrealizedPnlPct: number;
  orders: OrderState[];
  riskWarnings: string[];
  suggestions: string[];
}

// ─── NEWS / EVENTS ───────────────────────────────────────────────────────

export interface NewsCard {
  cardType: "NEWS";
  headline: string;
  impact: "low" | "medium" | "high";
  assets: string[];
  source: string;
  meta: CardMeta;
}

export interface OnchainEventCard {
  cardType: "ONCHAIN_EVENT";
  description: string;
  amountUsd: number;
  context: string;
  asset: string;
  meta: CardMeta;
}

export interface DexAlertCard {
  cardType: "DEX_ALERT";
  description: string;
  asset: string;
  liquidityChange: number;
  meta: CardMeta;
}

// ─── SETUP_CARD ──────────────────────────────────────────────────────────

export interface SetupCard {
  cardType: "SETUP";
  asset: string;
  side: string;
  thesisShort: string;
  entryPrice: number;
  slPct: number;
  tpPct: number;
  confidence: number;
  meta: CardMeta;
}

// ─── New Use-Case Widgets ────────────────────────────────────────────────

export interface TradeReceipt {
  asset: string;
  side: OrderSide;
  avgFillPrice: number;
  filledQty: number;
  totalCostUsd: number;
  stopLoss: number;
  takeProfits: Array<{ price: number; label: string }>;
  unrealizedPnl: number;
  unrealizedPnlPct: number;
  positionId: string;
  reviewConditions: string[];
}

export interface RiskWarning {
  severity: "warning" | "critical";
  title: string;
  description: string;
  trigger: string;
  suggestedActions: string[];
  asset: string;
  positionId: string;
}

export interface CompareAsset {
  symbol: string;
  price: number;
  change24hPct: number;
  trend: string;
  smartMoneyFlow: string;
  riskScore: number;
  verdict: string;
}

export interface CompareData {
  assetA: CompareAsset;
  assetB: CompareAsset;
  conclusion: string;
  betterForStyle: Record<string, string>;
}

export interface TraceSignal {
  source: string;
  indicator: string;
  value: string;
  weight: "high" | "medium" | "low";
  direction: "bullish" | "bearish" | "neutral";
}

export interface DecisionTrace {
  asset: string;
  decision: "BUY" | "SELL" | "HOLD" | "AVOID";
  confidence: number;
  signals: TraceSignal[];
  criticalFactors: string[];
  riskFlags: string[];
  planId: string;
}

export interface OrderInfo {
  orderId: string;
  orderType: string;
  asset: string;
  side: OrderSide;
  price: number;
  filledPct: number;
  status: string;
  linkedSl: number;
  linkedTp: number;
}

export interface OrdersStatus {
  asset: string;
  orders: OrderInfo[];
  totalPending: number;
  totalFilled: number;
  avgFillPrice: number;
}

export interface IdeaCard {
  asset: string;
  side: OrderSide;
  timeframe: string;
  entryPrice: number;
  stopLoss: number;
  takeProfit: number;
  confidence: number;
  thesis: string;
  riskReward: number;
  tags: string[];
}

export interface ConfirmOrder {
  asset: string;
  side: OrderSide;
  entryPrice: number;
  stopLoss: number;
  takeProfits: Array<{ price: number; label: string }>;
  allocationPct: number;
  allocationUsd: number;
  riskReward: number;
  planId: string;
}

// ─── Union type for all widget data ──────────────────────────────────────

export type AnyWidgetCard =
  | MarketMoodCard
  | WhaleTrackerCard
  | TokenOnchainCard
  | NarrativePulseCard
  | PortfolioAnalysisCard
  | BtcAnalysisCard
  | QuickStatsCard
  | FlowPressureCard
  | LevelsCard
  | IndicatorsCard
  | NewsCard
  | OnchainEventCard
  | DexAlertCard
  | SetupCard
  | TradeReceipt
  | RiskWarning
  | CompareData
  | DecisionTrace
  | OrdersStatus
  | IdeaCard
  | ConfirmOrder;
