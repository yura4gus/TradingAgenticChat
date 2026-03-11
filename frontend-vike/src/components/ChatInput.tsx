import React, { useState, useRef, useEffect, useCallback } from "react";
import { SELL_PRESETS, BUY_PRESETS } from "@/lib/constants";

interface ExecutionPresetsProps {
  onPreset: (side: "buy" | "sell", value: string) => void;
  disabled: boolean;
}

interface ChatInputProps {
  onSend: (content: string) => void;
  onStop: () => void;
  disabled: boolean;
  loading: boolean;
  executionPresets?: ExecutionPresetsProps;
}

/**
 * ChatInput — message composer with send/stop controls.
 *
 * Features:
 *   - Auto-expanding textarea (up to 6 rows)
 *   - Enter to send, Shift+Enter for newline
 *   - Stop button while the agent is streaming
 *   - Integrated execution presets (Phase 7: replaces fixed ExecutionRail)
 */
export function ChatInput({ onSend, onStop, disabled, loading, executionPresets }: ChatInputProps) {
  const [value, setValue] = useState("");
  const [mode, setMode] = useState<"Plan" | "Trade">("Plan");
  const [model, setModel] = useState("RXAI v1");
  const [scenario, setScenario] = useState("Standard");
  const [showPresets, setShowPresets] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 160) + "px";
  }, [value]);

  // Focus on mount
  useEffect(() => {
    textareaRef.current?.focus();
  }, []);

  const handleSubmit = useCallback(() => {
    if (!value.trim() || disabled) return;
    onSend(value);
    setValue("");
    // Reset height
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  }, [value, disabled, onSend]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  return (
    <div className="rx-input-wrap">
      {/* Execution presets popover (Phase 7) */}
      {showPresets && executionPresets && (
        <div className="rx-input__presets">
          <div className="rx-input__presets-side rx-input__presets-side--sell">
            <span className="rx-input__presets-label">Sell</span>
            {SELL_PRESETS.map((p) => (
              <button
                key={`sell-${p}`}
                className="rx-input__preset-btn rx-input__preset-btn--sell"
                onClick={() => { executionPresets.onPreset("sell", p); setShowPresets(false); }}
                disabled={executionPresets.disabled}
              >
                {p}
              </button>
            ))}
          </div>
          <div className="rx-input__presets-side rx-input__presets-side--buy">
            <span className="rx-input__presets-label">Buy</span>
            {BUY_PRESETS.map((usd) => (
              <button
                key={`buy-${usd}`}
                className="rx-input__preset-btn rx-input__preset-btn--buy"
                onClick={() => { executionPresets.onPreset("buy", String(usd)); setShowPresets(false); }}
                disabled={executionPresets.disabled}
              >
                ${usd}
              </button>
            ))}
          </div>
        </div>
      )}

      <footer className="rx-input">
        <div className="rx-input__row">
          {executionPresets && (
            <button
              type="button"
              className={`rx-input__trade-btn ${showPresets ? "is-active" : ""}`}
              onClick={() => setShowPresets((v) => !v)}
              title="Quick trade presets"
            >
              {"\u26A1"}
            </button>
          )}

          <textarea
            ref={textareaRef}
            className="rx-input__textarea"
            placeholder="Ask about token, market analysis, trade setup..."
            aria-label="Chat message input"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled && !loading}
            rows={2}
          />

          {loading ? (
            <button
              className="rx-input__btn rx-input__btn--stop"
              onClick={onStop}
              title="Stop generation"
            >
              <StopIcon />
            </button>
          ) : (
            <button
              className="rx-input__btn rx-input__btn--send"
              onClick={handleSubmit}
              disabled={!value.trim() || disabled}
              title="Send message"
            >
              <SendIcon />
            </button>
          )}
        </div>

        <div className="rx-input__controls" aria-label="Input utility controls">
          <div className="rx-input__modes" role="tablist" aria-label="Mode">
            <button
              type="button"
              className={`rx-input__mode ${mode === "Plan" ? "is-active" : ""}`}
              onClick={() => setMode("Plan")}
            >
              Plan
            </button>
            <button
              type="button"
              className={`rx-input__mode ${mode === "Trade" ? "is-active" : ""}`}
              onClick={() => setMode("Trade")}
            >
              Trade
            </button>
          </div>

          <label className="rx-input__select-wrap" title="Model selector">
            <select value={model} onChange={(e) => setModel(e.target.value)}>
              <option>RXAI v1</option>
              <option>Sonnet</option>
              <option>Auto</option>
            </select>
          </label>

          <label className="rx-input__select-wrap" title="Scenario selector">
            <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
              <option>Standard</option>
              <option>Scalp</option>
              <option>Swing</option>
            </select>
          </label>
        </div>

        <div className="rx-input__hint">
          Enter to send · Shift+Enter for newline
        </div>
      </footer>
    </div>
  );
}

// ─── Icons ────────────────────────────────────────────────────────────────

function SendIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="22" y1="2" x2="11" y2="13" />
      <polygon points="22 2 15 22 11 13 2 9 22 2" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
      <rect x="4" y="4" width="16" height="16" rx="2" />
    </svg>
  );
}
