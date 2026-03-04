"""Design tokens — CSS custom properties for the RateXAI widget system.

All visual styling is driven by CSS custom properties. Frontend teams
override these tokens to apply their own design system.

Token categories:
  --rx-color-*       Colors (backgrounds, text, borders, accents)
  --rx-spacing-*     Spacing scale
  --rx-radius-*      Border radii
  --rx-font-*        Typography
  --rx-shadow-*      Shadows
  --rx-transition-*  Animations
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Dark theme tokens (default)
# ---------------------------------------------------------------------------

TOKENS: dict[str, str] = {
    # Core palette
    "--rx-color-bg": "#0d1117",
    "--rx-color-bg-card": "#161b22",
    "--rx-color-bg-card-hover": "#1c2129",
    "--rx-color-bg-section": "#1c2129",
    "--rx-color-bg-input": "#0d1117",
    "--rx-color-border": "#30363d",
    "--rx-color-border-subtle": "#21262d",
    "--rx-color-text": "#e6edf3",
    "--rx-color-text-secondary": "#8b949e",
    "--rx-color-text-muted": "#484f58",
    # Accent colors (RateXAI purple)
    "--rx-color-primary": "#8f59f9",
    "--rx-color-primary-hover": "#ab58ff",
    "--rx-color-success": "#3fb950",
    "--rx-color-success-bg": "rgba(63,185,80,0.15)",
    "--rx-color-danger": "#f85149",
    "--rx-color-danger-bg": "rgba(248,81,73,0.15)",
    "--rx-color-warning": "#d29922",
    "--rx-color-warning-bg": "rgba(210,153,34,0.15)",
    "--rx-color-info": "#8f59f9",
    "--rx-color-info-bg": "rgba(143,89,249,0.15)",
    # Semantic: trading
    "--rx-color-buy": "#3fb950",
    "--rx-color-buy-bg": "rgba(63,185,80,0.12)",
    "--rx-color-sell": "#f85149",
    "--rx-color-sell-bg": "rgba(248,81,73,0.12)",
    "--rx-color-neutral": "#8b949e",
    # Sentiment gradient
    "--rx-color-fear-extreme": "#f85149",
    "--rx-color-fear": "#d29922",
    "--rx-color-neutral-mood": "#8b949e",
    "--rx-color-greed": "#3fb950",
    "--rx-color-greed-extreme": "#56d364",
    # Spacing scale (4px base)
    "--rx-spacing-xs": "4px",
    "--rx-spacing-sm": "8px",
    "--rx-spacing-md": "12px",
    "--rx-spacing-lg": "16px",
    "--rx-spacing-xl": "20px",
    "--rx-spacing-2xl": "24px",
    "--rx-spacing-3xl": "32px",
    # Border radius
    "--rx-radius-sm": "4px",
    "--rx-radius-md": "8px",
    "--rx-radius-lg": "12px",
    "--rx-radius-full": "9999px",
    # Typography
    "--rx-font-family": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    "--rx-font-mono": "'JetBrains Mono', 'Fira Code', 'Consolas', monospace",
    "--rx-font-size-xs": "11px",
    "--rx-font-size-sm": "12px",
    "--rx-font-size-md": "13px",
    "--rx-font-size-base": "14px",
    "--rx-font-size-lg": "16px",
    "--rx-font-size-xl": "20px",
    "--rx-font-size-2xl": "24px",
    "--rx-font-weight-normal": "400",
    "--rx-font-weight-medium": "500",
    "--rx-font-weight-semibold": "600",
    "--rx-font-weight-bold": "700",
    "--rx-line-height": "1.5",
    # Shadows
    "--rx-shadow-sm": "0 1px 2px rgba(0,0,0,0.3)",
    "--rx-shadow-md": "0 2px 8px rgba(0,0,0,0.3)",
    "--rx-shadow-lg": "0 4px 16px rgba(0,0,0,0.4)",
    # Transitions
    "--rx-transition-fast": "150ms ease",
    "--rx-transition-normal": "250ms ease",
    # Progress bar / gauge
    "--rx-gauge-height": "6px",
    "--rx-gauge-bg": "#21262d",
    "--rx-gauge-track": "#30363d",
}


def build_css_tokens() -> str:
    """Generate CSS :root block with all design tokens."""
    lines = [":root {"]
    for key, value in TOKENS.items():
        lines.append(f"  {key}: {value};")
    lines.append("}")
    return "\n".join(lines)


def build_tokens_dict() -> dict[str, str]:
    """Return a copy of all tokens for programmatic use."""
    return dict(TOKENS)
