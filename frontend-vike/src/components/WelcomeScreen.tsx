import React from "react";

interface WelcomeScreenProps {
  onSuggestion: (text: string) => void;
  activeToken?: string;
}

/**
 * WelcomeScreen — shown when the chat is empty.
 * Displays quick-start suggestion chips.
 */
export function WelcomeScreen({ onSuggestion, activeToken = "ETH" }: WelcomeScreenProps) {
  const token = activeToken.toUpperCase();
  const suggestions = [
    { label: `${token} Dashboard`, text: "dashboard" },
    { label: `${token} Analysis`, text: `analyze ${token}` },
    { label: "Market Mood", text: "market mood" },
    { label: `${token} Trade Setup`, text: `plan ${token}` },
  ];

  return (
    <div className="rx-welcome">
      <div className="rx-welcome__logo">RateX<span>AI</span></div>
      <h2 className="rx-welcome__title">Trading Control Plane</h2>
      <p className="rx-welcome__subtitle">
        AI-powered analysis, trade planning, and execution.
        Ask anything about crypto markets.
      </p>

      <div className="rx-welcome__suggestions">
        {suggestions.map((s) => (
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
