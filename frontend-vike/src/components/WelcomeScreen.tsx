import React from "react";

interface WelcomeScreenProps {
  onSuggestion: (text: string) => void;
}

const SUGGESTIONS = [
  { label: "BTC Analysis", text: "Give me a full BTC analysis" },
  { label: "Market Mood", text: "What's the current market mood?" },
  { label: "Portfolio", text: "Analyze my portfolio" },
  { label: "Trade Setup", text: "Find me a good scalp setup on ETH" },
];

/**
 * WelcomeScreen — shown when the chat is empty.
 * Displays quick-start suggestion chips.
 */
export function WelcomeScreen({ onSuggestion }: WelcomeScreenProps) {
  return (
    <div className="rx-welcome">
      <div className="rx-welcome__logo">RateX<span>AI</span></div>
      <h2 className="rx-welcome__title">Trading Control Plane</h2>
      <p className="rx-welcome__subtitle">
        AI-powered analysis, trade planning, and execution.
        Ask anything about crypto markets.
      </p>

      <div className="rx-welcome__suggestions">
        {SUGGESTIONS.map((s) => (
          <button
            key={s.label}
            className="rx-welcome__chip"
            onClick={() => onSuggestion(s.text)}
          >
            {s.label}
          </button>
        ))}
      </div>
    </div>
  );
}
