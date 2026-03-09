interface WelcomeScreenProps {
  onSuggestion: (text: string) => void;
  onAction: (command: string, label?: string) => void;
  activeToken?: string;
}

/**
 * WelcomeScreen — shown when the chat is empty.
 * Displays quick-start suggestion chips.
 */
export function WelcomeScreen({ onSuggestion, onAction, activeToken = "ETH" }: WelcomeScreenProps) {
  const token = activeToken.toUpperCase();
  const suggestions = [
    { label: `${token} Dashboard`, command: "dashboard" },
    { label: `${token} Analysis`, command: "analyze" },
    { label: "Market Mood", command: "market mood" },
    { label: `${token} Trade Setup`, command: "plan" },
    { label: "Show Whales", command: "show whales" },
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
            onClick={() => onAction(s.command, s.label)}
          >
            {s.label}
          </button>
        ))}
      </div>

      <button className="rx-welcome__chip" onClick={() => onSuggestion("What can you do?")}> 
        What can you do?
      </button>
    </div>
  );
}
