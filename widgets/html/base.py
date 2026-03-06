"""Base HTML card — shared structure for all widget types.

Every widget renders as:
  <div class="rx-widget rx-widget--{type}" data-widget="{type}" data-asset="{asset}">
    <div class="rx-widget__header">...</div>
    <div class="rx-widget__body">...</div>
    <div class="rx-widget__footer">...</div>
  </div>

CSS classes follow BEM: rx-widget__element--modifier
Data attributes carry widget metadata for JS interactivity.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.actions import ActionGroup
from widgets.html.tokens import build_css_tokens


@dataclass
class CardHeader:
    """Widget card header."""

    icon: str = ""
    title: str = ""
    badge: str = ""  # e.g. "Live", "BUY", "4H"
    badge_variant: str = ""  # "live", "buy", "sell", "neutral", "info"
    asset: str = ""
    subtitle: str = ""

    def to_html(self) -> str:
        parts = ['<div class="rx-widget__header">']

        # Left: icon + title
        parts.append('  <div class="rx-widget__header-left">')
        if self.icon:
            parts.append(f'    <span class="rx-widget__icon">{self.icon}</span>')
        parts.append(f'    <span class="rx-widget__title">{_esc(self.title)}</span>')
        if self.asset:
            parts.append(f'    <span class="rx-widget__asset">{_esc(self.asset)}</span>')
        parts.append("  </div>")

        # Right: badge + subtitle
        parts.append('  <div class="rx-widget__header-right">')
        if self.subtitle:
            parts.append(f'    <span class="rx-widget__subtitle">{_esc(self.subtitle)}</span>')
        if self.badge:
            variant_cls = f" rx-badge--{self.badge_variant}" if self.badge_variant else ""
            parts.append(f'    <span class="rx-badge{variant_cls}">{_esc(self.badge)}</span>')
        parts.append("  </div>")

        parts.append("</div>")
        return "\n".join(parts)


@dataclass
class CardMeta:
    """Widget footer metadata."""

    sources: int = 0
    confidence: int = 0
    updated_ago: str = ""

    def to_html(self) -> str:
        if not any([self.sources, self.confidence, self.updated_ago]):
            return ""
        parts = ['<div class="rx-widget__meta">']
        if self.sources:
            parts.append(f'  <span class="rx-meta__sources">{self.sources} sources</span>')
        if self.confidence:
            parts.append(f'  <span class="rx-meta__confidence">Conf: {self.confidence}%</span>')
        if self.updated_ago:
            parts.append(f'  <span class="rx-meta__updated">{_esc(self.updated_ago)}</span>')
        parts.append("</div>")
        return "\n".join(parts)


@dataclass
class WidgetCard:
    """Complete HTML widget card."""

    widget_type: str  # "MARKET_MOOD", "WHALE_TRACKER", etc.
    header: CardHeader
    body_html: str = ""
    meta: CardMeta = field(default_factory=CardMeta)
    actions: ActionGroup = field(default_factory=ActionGroup)
    asset: str = ""
    extra_classes: list[str] = field(default_factory=list)
    extra_data: dict[str, str] = field(default_factory=dict)

    def to_html(self, include_styles: bool = True) -> str:
        """Render the full widget as an HTML string.

        Args:
            include_styles: If True, embeds the CSS tokens and base styles.
                Set to False when rendering multiple widgets (include once).
        """
        cls_list = [
            "rx-widget",
            f"rx-widget--{self.widget_type.lower().replace('_', '-')}",
        ] + self.extra_classes
        cls_str = " ".join(cls_list)

        data_attrs = [
            f'data-widget="{self.widget_type}"',
        ]
        if self.asset:
            data_attrs.append(f'data-asset="{_esc_attr(self.asset)}"')
        for key, val in self.extra_data.items():
            data_attrs.append(f'data-{key}="{_esc_attr(val)}"')
        data_str = " ".join(data_attrs)

        parts = []
        if include_styles:
            parts.append(f"<style>\n{_base_styles()}\n</style>")

        parts.append(f'<div class="{cls_str}" {data_str}>')
        parts.append(self.header.to_html())

        if self.body_html:
            parts.append('<div class="rx-widget__body">')
            parts.append(self.body_html)
            parts.append("</div>")

        footer_parts = []
        meta_html = self.meta.to_html()
        if meta_html:
            footer_parts.append(meta_html)
        actions_html = self.actions.to_html()
        if actions_html:
            footer_parts.append(actions_html)
        if footer_parts:
            parts.append('<div class="rx-widget__footer">')
            parts.extend(footer_parts)
            parts.append("</div>")

        parts.append("</div>")

        return "\n".join(parts)


# ---------------------------------------------------------------------------
# Shared HTML helpers
# ---------------------------------------------------------------------------


def gauge_bar(value: float, max_val: float = 100, variant: str = "primary", label: str = "") -> str:
    """Render a horizontal gauge/progress bar."""
    pct = min(100, max(0, (value / max_val) * 100)) if max_val > 0 else 0
    label_html = f'<span class="rx-gauge__label">{_esc(label)}</span>' if label else ""
    return (
        f'<div class="rx-gauge rx-gauge--{variant}">'
        f"{label_html}"
        f'<div class="rx-gauge__track">'
        f'<div class="rx-gauge__fill" style="width:{pct:.0f}%"></div>'
        f"</div>"
        f'<span class="rx-gauge__value">{value:.0f}</span>'
        f"</div>"
    )


def split_bar(
    left_pct: float, right_pct: float, left_label: str = "", right_label: str = ""
) -> str:
    """Render a buy/sell split bar (green left, red right)."""
    return (
        f'<div class="rx-split-bar">'
        f'<span class="rx-split-bar__label rx-split-bar__label--left">{_esc(left_label)}</span>'
        f'<div class="rx-split-bar__track">'
        f'<div class="rx-split-bar__buy" style="width:{left_pct:.0f}%"></div>'
        f'<div class="rx-split-bar__sell" style="width:{right_pct:.0f}%"></div>'
        f"</div>"
        f'<span class="rx-split-bar__label rx-split-bar__label--right">{_esc(right_label)}</span>'
        f"</div>"
    )


def stat_row(label: str, value: str, variant: str = "", icon: str = "", raw: bool = False) -> str:
    """Render a single stat key-value row.

    Args:
        raw: If True, value is injected as-is (already contains HTML).
    """
    v_cls = f" rx-stat--{variant}" if variant else ""
    icon_html = f'<span class="rx-stat__icon">{icon}</span>' if icon else ""
    val_html = value if raw else _esc(value)
    return (
        f'<div class="rx-stat{v_cls}">'
        f"{icon_html}"
        f'<span class="rx-stat__label">{_esc(label)}</span>'
        f'<span class="rx-stat__value">{val_html}</span>'
        f"</div>"
    )


def kv_grid(items: list[tuple[str, str]], columns: int = 2) -> str:
    """Render a key-value grid layout."""
    parts = [f'<div class="rx-kv-grid rx-kv-grid--cols-{columns}">']
    for label, value in items:
        parts.append(
            f'<div class="rx-kv-grid__item">'
            f'<span class="rx-kv-grid__label">{_esc(label)}</span>'
            f'<span class="rx-kv-grid__value">{_esc(value)}</span>'
            f"</div>"
        )
    parts.append("</div>")
    return "\n".join(parts)


def section(title: str, body: str, collapsible: bool = False) -> str:
    """Render a titled section inside the widget body."""
    collapse_cls = " rx-section--collapsible" if collapsible else ""
    return (
        f'<div class="rx-section{collapse_cls}">'
        f'<div class="rx-section__title">{_esc(title)}</div>'
        f'<div class="rx-section__content">{body}</div>'
        f"</div>"
    )


def tag(text: str, variant: str = "neutral") -> str:
    """Render an inline tag/chip."""
    return f'<span class="rx-tag rx-tag--{variant}">{_esc(text)}</span>'


def signal_dot(signal: str) -> str:
    """Render a colored signal dot (bullish/bearish/neutral)."""
    return f'<span class="rx-dot rx-dot--{signal}"></span>'


def format_usd(value: float, compact: bool = True) -> str:
    """Format USD value with appropriate suffix."""
    if compact and abs(value) >= 1e9:
        return f"${value / 1e9:.1f}B"
    if compact and abs(value) >= 1e6:
        return f"${value / 1e6:.1f}M"
    if compact and abs(value) >= 1e3:
        return f"${value / 1e3:.0f}K"
    return f"${value:,.2f}"


def format_pct(value: float, with_sign: bool = True) -> str:
    """Format percentage with optional sign."""
    sign = "+" if with_sign and value > 0 else ""
    return f"{sign}{value:.1f}%"


def _esc(text: str) -> str:
    """Escape text for use inside HTML elements.

    Performs standard HTML entity escaping: &, <, >.
    The '&' MUST be replaced first to avoid double-encoding.

    Note: Chainlit's frontend renders raw HTML in CustomElements,
    so this escaping is necessary for safety in all contexts.
    """
    s = str(text)
    s = s.replace("&", "&amp;")
    s = s.replace("<", "&lt;")
    s = s.replace(">", "&gt;")
    return s


def _esc_attr(text: str) -> str:
    """Escape text for use in HTML attribute values (stricter)."""
    s = str(text)
    s = s.replace("&", "&amp;")
    s = s.replace('"', "&quot;")
    s = s.replace("<", "&lt;")
    s = s.replace(">", "&gt;")
    return s


# ---------------------------------------------------------------------------
# Embedded base stylesheet
# ---------------------------------------------------------------------------

_CACHED_STYLES: str | None = None


def invalidate_styles_cache() -> None:
    """Clear the cached base stylesheet.

    Call this when CSS tokens change (e.g., theme switch in dev mode).
    """
    global _CACHED_STYLES
    _CACHED_STYLES = None


def _base_styles() -> str:
    """Return the base CSS for all widgets (tokens + structure).

    Cached after first build. Call ``invalidate_styles_cache()`` to
    force a rebuild (e.g., after token/theme changes).
    """
    global _CACHED_STYLES
    if _CACHED_STYLES is not None:
        return _CACHED_STYLES

    tokens = build_css_tokens()
    _CACHED_STYLES = f"""{tokens}

/* ===== RX Widget Base ===== */
.rx-widget {{
  font-family: var(--rx-font-family);
  font-size: var(--rx-font-size-base);
  line-height: var(--rx-line-height);
  color: var(--rx-color-text);
  background: var(--rx-color-bg-card);
  border: 1px solid var(--rx-color-border);
  border-radius: var(--rx-radius-lg);
  overflow: hidden;
  margin: var(--rx-spacing-sm) 0;
  box-shadow: var(--rx-shadow-sm);
  transition: border-color var(--rx-transition-fast);
}}
.rx-widget:hover {{
  border-color: var(--rx-color-primary);
}}

/* Header */
.rx-widget__header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--rx-spacing-md) var(--rx-spacing-lg);
  border-bottom: 1px solid var(--rx-color-border-subtle);
  background: var(--rx-color-bg-section);
}}
.rx-widget__header-left {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
}}
.rx-widget__header-right {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
}}
.rx-widget__icon {{
  font-size: var(--rx-font-size-lg);
}}
.rx-widget__title {{
  font-size: var(--rx-font-size-md);
  font-weight: var(--rx-font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--rx-color-text-secondary);
}}
.rx-widget__asset {{
  font-weight: var(--rx-font-weight-bold);
  color: var(--rx-color-text);
}}
.rx-widget__subtitle {{
  font-size: var(--rx-font-size-sm);
  color: var(--rx-color-text-muted);
}}

/* Badge */
.rx-badge {{
  display: inline-flex;
  align-items: center;
  padding: 2px var(--rx-spacing-sm);
  border-radius: var(--rx-radius-full);
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  background: var(--rx-color-bg-section);
  color: var(--rx-color-text-secondary);
  border: 1px solid var(--rx-color-border);
}}
.rx-badge--live {{
  background: var(--rx-color-success-bg);
  color: var(--rx-color-success);
  border-color: var(--rx-color-success);
}}
.rx-badge--buy {{
  background: var(--rx-color-buy-bg);
  color: var(--rx-color-buy);
  border-color: var(--rx-color-buy);
}}
.rx-badge--sell {{
  background: var(--rx-color-sell-bg);
  color: var(--rx-color-sell);
  border-color: var(--rx-color-sell);
}}
.rx-badge--info {{
  background: var(--rx-color-info-bg);
  color: var(--rx-color-info);
  border-color: var(--rx-color-info);
}}

/* Body */
.rx-widget__body {{
  padding: var(--rx-spacing-lg);
}}

/* Footer */
.rx-widget__footer {{
  padding: var(--rx-spacing-md) var(--rx-spacing-lg);
  border-top: 1px solid var(--rx-color-border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--rx-spacing-sm);
}}

/* Meta */
.rx-widget__meta {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-md);
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-muted);
}}

/* ===== Components ===== */

/* Gauge */
.rx-gauge {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
  margin: var(--rx-spacing-xs) 0;
}}
.rx-gauge__track {{
  flex: 1;
  height: var(--rx-gauge-height);
  background: var(--rx-gauge-bg);
  border-radius: var(--rx-radius-full);
  overflow: hidden;
}}
.rx-gauge__fill {{
  height: 100%;
  border-radius: var(--rx-radius-full);
  transition: width var(--rx-transition-normal);
}}
.rx-gauge--primary .rx-gauge__fill {{ background: var(--rx-color-primary); }}
.rx-gauge--success .rx-gauge__fill {{ background: var(--rx-color-success); }}
.rx-gauge--danger .rx-gauge__fill {{ background: var(--rx-color-danger); }}
.rx-gauge--warning .rx-gauge__fill {{ background: var(--rx-color-warning); }}
.rx-gauge__label {{
  font-size: var(--rx-font-size-sm);
  color: var(--rx-color-text-secondary);
  min-width: 60px;
}}
.rx-gauge__value {{
  font-size: var(--rx-font-size-sm);
  font-weight: var(--rx-font-weight-semibold);
  font-family: var(--rx-font-mono);
  min-width: 30px;
  text-align: right;
}}

/* Split bar (buy/sell) */
.rx-split-bar {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
  margin: var(--rx-spacing-xs) 0;
}}
.rx-split-bar__track {{
  flex: 1;
  display: flex;
  height: var(--rx-gauge-height);
  border-radius: var(--rx-radius-full);
  overflow: hidden;
}}
.rx-split-bar__buy {{ background: var(--rx-color-buy); }}
.rx-split-bar__sell {{ background: var(--rx-color-sell); }}
.rx-split-bar__label {{
  font-size: var(--rx-font-size-sm);
  font-family: var(--rx-font-mono);
  min-width: 36px;
}}
.rx-split-bar__label--left {{ color: var(--rx-color-buy); text-align: right; }}
.rx-split-bar__label--right {{ color: var(--rx-color-sell); text-align: left; }}

/* Stat row */
.rx-stat {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--rx-spacing-xs) 0;
  border-bottom: 1px solid var(--rx-color-border-subtle);
}}
.rx-stat:last-child {{ border-bottom: none; }}
.rx-stat__icon {{ margin-right: var(--rx-spacing-xs); }}
.rx-stat__label {{
  font-size: var(--rx-font-size-sm);
  color: var(--rx-color-text-secondary);
}}
.rx-stat__value {{
  font-family: var(--rx-font-mono);
  font-size: var(--rx-font-size-sm);
  font-weight: var(--rx-font-weight-medium);
}}
.rx-stat--success .rx-stat__value {{ color: var(--rx-color-success); }}
.rx-stat--danger .rx-stat__value {{ color: var(--rx-color-danger); }}
.rx-stat--warning .rx-stat__value {{ color: var(--rx-color-warning); }}

/* KV Grid */
.rx-kv-grid {{
  display: grid;
  gap: var(--rx-spacing-sm);
  margin: var(--rx-spacing-sm) 0;
}}
.rx-kv-grid--cols-2 {{ grid-template-columns: repeat(2, 1fr); }}
.rx-kv-grid--cols-3 {{ grid-template-columns: repeat(3, 1fr); }}
.rx-kv-grid--cols-4 {{ grid-template-columns: repeat(4, 1fr); }}
.rx-kv-grid__item {{
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--rx-spacing-sm);
  background: var(--rx-color-bg-section);
  border-radius: var(--rx-radius-sm);
}}
.rx-kv-grid__label {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}}
.rx-kv-grid__value {{
  font-size: var(--rx-font-size-base);
  font-weight: var(--rx-font-weight-semibold);
  font-family: var(--rx-font-mono);
}}

/* Section */
.rx-section {{
  margin: var(--rx-spacing-md) 0;
}}
.rx-section:first-child {{ margin-top: 0; }}
.rx-section__title {{
  font-size: var(--rx-font-size-sm);
  font-weight: var(--rx-font-weight-semibold);
  color: var(--rx-color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: var(--rx-spacing-sm);
  padding-bottom: var(--rx-spacing-xs);
  border-bottom: 1px solid var(--rx-color-border-subtle);
}}
.rx-section__content {{
  /* content inherits */
}}

/* Tag */
.rx-tag {{
  display: inline-flex;
  align-items: center;
  padding: 2px var(--rx-spacing-sm);
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-medium);
}}
.rx-tag--neutral {{
  background: var(--rx-color-bg-section);
  color: var(--rx-color-text-secondary);
}}
.rx-tag--success {{ background: var(--rx-color-success-bg); color: var(--rx-color-success); }}
.rx-tag--danger {{ background: var(--rx-color-danger-bg); color: var(--rx-color-danger); }}
.rx-tag--warning {{ background: var(--rx-color-warning-bg); color: var(--rx-color-warning); }}
.rx-tag--info {{ background: var(--rx-color-info-bg); color: var(--rx-color-info); }}

/* Signal dot */
.rx-dot {{
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 4px;
}}
.rx-dot--bullish {{ background: var(--rx-color-buy); }}
.rx-dot--bearish {{ background: var(--rx-color-sell); }}
.rx-dot--neutral {{ background: var(--rx-color-neutral); }}

/* ===== Action Buttons ===== */
.rx-actions {{
  display: flex;
  gap: var(--rx-spacing-sm);
}}
.rx-actions--row {{ flex-direction: row; }}
.rx-actions--column {{ flex-direction: column; }}
.rx-actions--spread {{ justify-content: space-between; width: 100%; }}

.rx-action {{
  display: inline-flex;
  align-items: center;
  gap: var(--rx-spacing-xs);
  padding: var(--rx-spacing-xs) var(--rx-spacing-md);
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-sm);
  font-weight: var(--rx-font-weight-medium);
  cursor: pointer;
  border: 1px solid transparent;
  transition: all var(--rx-transition-fast);
  white-space: nowrap;
}}
.rx-action--primary {{
  background: var(--rx-color-primary);
  color: #fff;
}}
.rx-action--primary:hover {{
  background: var(--rx-color-primary-hover);
}}
.rx-action--secondary {{
  background: transparent;
  color: var(--rx-color-primary);
  border-color: var(--rx-color-border);
}}
.rx-action--secondary:hover {{
  background: var(--rx-color-bg-section);
}}
.rx-action--danger {{
  background: var(--rx-color-danger);
  color: #fff;
}}
.rx-action--success {{
  background: var(--rx-color-success);
  color: #fff;
}}
.rx-action--ghost {{
  background: transparent;
  color: var(--rx-color-text-secondary);
}}
.rx-action--ghost:hover {{
  color: var(--rx-color-text);
}}
.rx-action--disabled {{
  opacity: 0.4;
  cursor: not-allowed;
  pointer-events: none;
}}

/* ===== Table ===== */
.rx-table {{
  width: 100%;
  border-collapse: collapse;
  font-size: var(--rx-font-size-sm);
}}
.rx-table th {{
  text-align: left;
  font-weight: var(--rx-font-weight-medium);
  color: var(--rx-color-text-muted);
  padding: var(--rx-spacing-xs) var(--rx-spacing-sm);
  border-bottom: 1px solid var(--rx-color-border);
  font-size: var(--rx-font-size-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}}
.rx-table td {{
  padding: var(--rx-spacing-xs) var(--rx-spacing-sm);
  border-bottom: 1px solid var(--rx-color-border-subtle);
  font-family: var(--rx-font-mono);
}}
.rx-table tr:last-child td {{ border-bottom: none; }}

/* ===== Sentiment Scale ===== */
.rx-sentiment-scale {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--rx-spacing-sm) 0;
  position: relative;
}}
.rx-sentiment-scale__track {{
  flex: 1;
  height: 8px;
  border-radius: var(--rx-radius-full);
  background: linear-gradient(to right,
    var(--rx-color-fear-extreme),
    var(--rx-color-fear),
    var(--rx-color-neutral-mood),
    var(--rx-color-greed),
    var(--rx-color-greed-extreme)
  );
  position: relative;
}}
.rx-sentiment-scale__marker {{
  position: absolute;
  top: -4px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--rx-color-text);
  border: 2px solid var(--rx-color-bg-card);
  transform: translateX(-50%);
  box-shadow: var(--rx-shadow-sm);
}}

/* ===== Alert/Warning ===== */
.rx-alert {{
  display: flex;
  align-items: flex-start;
  gap: var(--rx-spacing-sm);
  padding: var(--rx-spacing-sm) var(--rx-spacing-md);
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-sm);
  margin: var(--rx-spacing-xs) 0;
}}
.rx-alert--warning {{
  background: var(--rx-color-warning-bg);
  color: var(--rx-color-warning);
  border-left: 3px solid var(--rx-color-warning);
}}
.rx-alert--danger {{
  background: var(--rx-color-danger-bg);
  color: var(--rx-color-danger);
  border-left: 3px solid var(--rx-color-danger);
}}
.rx-alert--success {{
  background: var(--rx-color-success-bg);
  color: var(--rx-color-success);
  border-left: 3px solid var(--rx-color-success);
}}
.rx-alert--info {{
  background: var(--rx-color-info-bg);
  color: var(--rx-color-info);
  border-left: 3px solid var(--rx-color-info);
}}

/* ===== Price Level Ladder ===== */
.rx-level {{
  display: flex;
  align-items: center;
  padding: var(--rx-spacing-xs) var(--rx-spacing-sm);
  gap: var(--rx-spacing-sm);
  border-bottom: 1px solid var(--rx-color-border-subtle);
}}
.rx-level:last-child {{ border-bottom: none; }}
.rx-level--resistance {{ border-left: 3px solid var(--rx-color-sell); }}
.rx-level--support {{ border-left: 3px solid var(--rx-color-buy); }}
.rx-level--current {{
  border-left: 3px solid var(--rx-color-primary);
  background: var(--rx-color-info-bg);
}}
.rx-level__price {{
  font-family: var(--rx-font-mono);
  font-weight: var(--rx-font-weight-semibold);
  min-width: 80px;
}}
.rx-level__label {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-secondary);
  flex: 1;
}}
.rx-level__strength {{
  font-size: var(--rx-font-size-xs);
}}

/* ===== Transaction Row ===== */
.rx-tx {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
  padding: var(--rx-spacing-sm);
  border-bottom: 1px solid var(--rx-color-border-subtle);
  font-size: var(--rx-font-size-sm);
}}
.rx-tx:last-child {{ border-bottom: none; }}
.rx-tx__icon {{ font-size: var(--rx-font-size-lg); }}
.rx-tx__details {{ flex: 1; }}
.rx-tx__address {{ font-family: var(--rx-font-mono); color: var(--rx-color-text-secondary); }}
.rx-tx__amount {{ font-family: var(--rx-font-mono); font-weight: var(--rx-font-weight-semibold); }}
.rx-tx__signal {{ font-size: var(--rx-font-size-xs); }}
"""
    return _CACHED_STYLES
