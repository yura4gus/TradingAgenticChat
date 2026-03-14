interface ExecutionRailProps {
  onPreset: (side: "buy" | "sell", value: string) => void;
  disabled: boolean;
}

export function ExecutionRail({ onPreset, disabled }: ExecutionRailProps) {
  return (
    <div className="rx-execution-rail" aria-label="Quick execution presets">
      <div className="rx-execution-rail__side rx-execution-rail__side--sell">
        <button className="rx-execution-rail__axis rx-execution-rail__axis--sell" disabled>S</button>
        {["10%", "20%", "50%", "100%"].map((p) => (
          <button
            key={`sell-${p}`}
            className="rx-execution-rail__btn rx-execution-rail__btn--sell"
            onClick={() => onPreset("sell", p)}
            disabled={disabled}
          >
            {p}
          </button>
        ))}
      </div>
      <div className="rx-execution-rail__side rx-execution-rail__side--buy">
        <button className="rx-execution-rail__axis rx-execution-rail__axis--buy" disabled>B</button>
        {[50, 100, 300, 500, 1000].map((usd) => (
          <button
            key={`buy-${usd}`}
            className="rx-execution-rail__btn rx-execution-rail__btn--buy"
            onClick={() => onPreset("buy", String(usd))}
            disabled={disabled}
          >
            ${usd}
          </button>
        ))}
      </div>
    </div>
  );
}
