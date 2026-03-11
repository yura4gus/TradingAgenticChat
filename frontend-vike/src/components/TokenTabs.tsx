import { useCallback } from "react";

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
 *
 * Phase 3: Added aria-labels, role=tablist, and arrow key navigation (F-31).
 */
export function TokenTabs({
  tokens = DEFAULT_TOKENS,
  activeToken,
  onSelect,
}: TokenTabsProps) {
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent, index: number) => {
      let nextIndex: number | null = null;

      if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        nextIndex = (index + 1) % tokens.length;
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        nextIndex = (index - 1 + tokens.length) % tokens.length;
      } else if (e.key === "Home") {
        e.preventDefault();
        nextIndex = 0;
      } else if (e.key === "End") {
        e.preventDefault();
        nextIndex = tokens.length - 1;
      }

      if (nextIndex !== null) {
        const nextSymbol = tokens[nextIndex].symbol;
        onSelect(nextSymbol);
        // Focus the next tab button
        const container = (e.target as HTMLElement).closest(".rx-tokens");
        const buttons = container?.querySelectorAll<HTMLButtonElement>('[role="tab"]');
        buttons?.[nextIndex]?.focus();
      }
    },
    [tokens, onSelect],
  );

  return (
    <div className="rx-tokens" role="tablist" aria-label="Asset tokens">
      {tokens.map((t, index) => (
        <button
          key={t.symbol}
          role="tab"
          aria-selected={t.symbol === activeToken}
          aria-label={`Switch to ${t.name} (${t.symbol})`}
          tabIndex={t.symbol === activeToken ? 0 : -1}
          className={`rx-tokens__tab ${
            t.symbol === activeToken ? "rx-tokens__tab--active" : ""
          }`}
          onClick={() => onSelect(t.symbol)}
          onKeyDown={(e) => handleKeyDown(e, index)}
          title={t.name}
        >
          {t.symbol}
        </button>
      ))}
    </div>
  );
}
