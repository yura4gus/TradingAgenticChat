import React from "react";

interface Token {
  symbol: string;
  name: string;
}

const DEFAULT_TOKENS: Token[] = [
  { symbol: "BTC", name: "Bitcoin" },
  { symbol: "ETH", name: "Ethereum" },
  { symbol: "SOL", name: "Solana" },
  { symbol: "BNB", name: "BNB" },
  { symbol: "ARB", name: "Arbitrum" },
];

interface TokenTabsProps {
  tokens?: Token[];
  activeToken?: string;
  onSelect: (symbol: string) => void;
}

/**
 * TokenTabs — horizontal scrollable tabs for switching between crypto assets.
 * Shows in the chat header area. Selecting a token sends an analysis request.
 */
export function TokenTabs({
  tokens = DEFAULT_TOKENS,
  activeToken,
  onSelect,
}: TokenTabsProps) {
  return (
    <div className="rx-tokens">
      {tokens.map((t) => (
        <button
          key={t.symbol}
          className={`rx-tokens__tab ${
            t.symbol === activeToken ? "rx-tokens__tab--active" : ""
          }`}
          onClick={() => onSelect(t.symbol)}
          title={t.name}
        >
          {t.symbol}
        </button>
      ))}
    </div>
  );
}
