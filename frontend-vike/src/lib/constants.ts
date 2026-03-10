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
