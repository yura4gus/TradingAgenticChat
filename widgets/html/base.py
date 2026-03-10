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
from widgets.html.styles import base_styles as _base_styles, invalidate_styles_cache  # noqa: F401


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
    data_source: str = ""  # "llm", "mcp", "demo", "mock" — for debug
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
        if self.data_source:
            data_attrs.append(f'data-source="{_esc_attr(self.data_source)}"')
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

    Note: The frontend renders raw HTML in CustomElements,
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


