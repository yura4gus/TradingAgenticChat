"""Design tokens — CSS custom properties for the RateXAI widget system.

All visual styling is driven by CSS custom properties. Frontend teams
override these tokens to apply their own design system.

Source of truth: frontend-vike/src/design-system.ts (§A1 COLORS)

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
# Dark theme tokens (RateXAI Unified Design System v1.0)
# ---------------------------------------------------------------------------

TOKENS: dict[str, str] = {
    # Core palette (§A1 Base)
    "--rx-color-bg": "#11161b",
    "--rx-color-bg-card": "#1d2732",
    "--rx-color-bg-card-hover": "#414e5e",
    "--rx-color-bg-section": "#161d26",
    "--rx-color-bg-input": "#11161b",
    "--rx-color-border": "#353742",
    "--rx-color-border-subtle": "#1d2732",
    "--rx-color-text": "#ffffff",
    "--rx-color-text-secondary": "#a7abc3",
    "--rx-color-text-muted": "#848798",
    # Accent colors (complement purple)
    "--rx-color-primary": "#901dea",
    "--rx-color-primary-hover": "#b659ff",
    "--rx-color-success": "#30fd82",
    "--rx-color-success-bg": "rgba(21,57,43,1)",
    "--rx-color-danger": "#ff495f",
    "--rx-color-danger-bg": "rgba(80,37,37,1)",
    "--rx-color-warning": "#ff9f44",
    "--rx-color-warning-bg": "rgba(44,33,23,1)",
    "--rx-color-info": "#901dea",
    "--rx-color-info-bg": "rgba(144,29,234,0.15)",
    # Semantic: trading
    "--rx-color-buy": "#30fd82",
    "--rx-color-buy-bg": "rgba(48,253,130,0.12)",
    "--rx-color-sell": "#ff495f",
    "--rx-color-sell-bg": "rgba(255,73,95,0.12)",
    "--rx-color-neutral": "#848798",
    # Sentiment gradient
    "--rx-color-fear-extreme": "#ff495f",
    "--rx-color-fear": "#ff9f44",
    "--rx-color-neutral-mood": "#848798",
    "--rx-color-greed": "#30fd82",
    "--rx-color-greed-extreme": "#94ffbf",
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
    # Typography (§A3 — Work Sans)
    "--rx-font-family": (
        "'Work Sans', -apple-system, BlinkMacSystemFont, "
        "'Segoe UI', sans-serif"
    ),
    "--rx-font-mono": (
        "'JetBrains Mono', 'Fira Code', 'Consolas', monospace"
    ),
    "--rx-font-size-xs": "12px",
    "--rx-font-size-sm": "14px",
    "--rx-font-size-md": "16px",
    "--rx-font-size-base": "14px",
    "--rx-font-size-lg": "18px",
    "--rx-font-size-xl": "22px",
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
    # Transitions (§A8)
    "--rx-transition-fast": "200ms ease",
    "--rx-transition-normal": "300ms ease",
    # Progress bar / gauge
    "--rx-gauge-height": "6px",
    "--rx-gauge-bg": "#1d2732",
    "--rx-gauge-track": "#353742",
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
