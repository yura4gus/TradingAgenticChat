/**
 * Shared constants — single source of truth for asset defaults and known symbols.
 *
 * Backend equivalent: chat/session_state.py → DEFAULT_ASSET_SYMBOL, KNOWN_ASSETS
 */

/** Default asset used when no explicit selection exists. Must match backend. */
export const DEFAULT_ASSET = "BTC";

/** All supported asset symbols. Order matches backend KNOWN_ASSETS and TokenTabs. */
export const KNOWN_ASSETS = ["BTC", "ETH", "SOL", "BNB", "ARB"] as const;

export type AssetSymbol = (typeof KNOWN_ASSETS)[number];

/** localStorage key for persisting last-used token across sessions. */
export const LAST_TOKEN_KEY = "ratexai-last-token";

// ---------------------------------------------------------------------------
// Coin cache limits
// ---------------------------------------------------------------------------

/** Maximum number of coins cached in memory (LRU eviction). */
export const MAX_CACHED_COINS = 10;

/** Maximum messages stored per coin in the local cache. */
export const MAX_MESSAGES_PER_COIN = 200;

// ---------------------------------------------------------------------------
// Execution presets (ChatInput quick-trade buttons)
// ---------------------------------------------------------------------------

/** Sell percentage presets shown in the quick-trade popover. */
export const SELL_PRESETS = ["10%", "20%", "50%", "100%"] as const;

/** Buy USD amount presets shown in the quick-trade popover. */
export const BUY_PRESETS = [50, 100, 300, 500, 1000] as const;

// ---------------------------------------------------------------------------
// Action name → human-readable label mapping
// ---------------------------------------------------------------------------

export const ACTION_LABELS: Record<string, string> = {
  show_dashboard: "Dashboard",
  qa_daily_alpha: "Trade Setup",
  generate_setup: "Trade Setup",
  qa_sentiment: "Market Mood",
  qa_whale_tracker: "Whale Moves",
  qa_btc_analysis: "Full Analysis",
  qa_trade_ideas: "Trade Ideas",
  qa_compare: "Compare",
};
