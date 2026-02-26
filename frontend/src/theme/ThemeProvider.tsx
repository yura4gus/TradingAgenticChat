/**
 * Theme Provider — injects CSS custom properties into the DOM.
 *
 * Usage:
 *   <ThemeProvider overrides={{ '--rx-color-primary': '#ff6600' }}>
 *     <App />
 *   </ThemeProvider>
 *
 * Design tokens are defined in Python (widgets/html/tokens.py) and
 * mirrored here. Frontend teams override tokens via the `overrides` prop.
 */

import React, { useEffect, useMemo } from "react";

/** Default dark theme tokens — must match widgets/html/tokens.py */
export const DEFAULT_TOKENS: Record<string, string> = {
  "--rx-color-bg": "#0d1117",
  "--rx-color-bg-card": "#161b22",
  "--rx-color-bg-card-hover": "#1c2129",
  "--rx-color-bg-section": "#1c2129",
  "--rx-color-border": "#30363d",
  "--rx-color-border-subtle": "#21262d",
  "--rx-color-text": "#e6edf3",
  "--rx-color-text-secondary": "#8b949e",
  "--rx-color-text-muted": "#484f58",
  "--rx-color-primary": "#58a6ff",
  "--rx-color-primary-hover": "#79c0ff",
  "--rx-color-success": "#3fb950",
  "--rx-color-success-bg": "rgba(63,185,80,0.15)",
  "--rx-color-danger": "#f85149",
  "--rx-color-danger-bg": "rgba(248,81,73,0.15)",
  "--rx-color-warning": "#d29922",
  "--rx-color-warning-bg": "rgba(210,153,34,0.15)",
  "--rx-color-info": "#58a6ff",
  "--rx-color-info-bg": "rgba(88,166,255,0.15)",
  "--rx-color-buy": "#3fb950",
  "--rx-color-buy-bg": "rgba(63,185,80,0.12)",
  "--rx-color-sell": "#f85149",
  "--rx-color-sell-bg": "rgba(248,81,73,0.12)",
  "--rx-font-family":
    "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  "--rx-font-mono":
    "'JetBrains Mono', 'Fira Code', 'Consolas', monospace",
};

interface ThemeProviderProps {
  children: React.ReactNode;
  overrides?: Record<string, string>;
}

export const ThemeProvider: React.FC<ThemeProviderProps> = ({
  children,
  overrides = {},
}) => {
  const merged = useMemo(
    () => ({ ...DEFAULT_TOKENS, ...overrides }),
    [overrides],
  );

  useEffect(() => {
    const root = document.documentElement;
    for (const [key, value] of Object.entries(merged)) {
      root.style.setProperty(key, value);
    }
    return () => {
      for (const key of Object.keys(merged)) {
        root.style.removeProperty(key);
      }
    };
  }, [merged]);

  return <>{children}</>;
};
