"""HTML Widget: BTC Analysis — comprehensive report with scenarios."""

from __future__ import annotations

from models.widgets import BtcAnalysisCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    kv_grid,
    section,
)

SCENARIO_COLORS = {"Base": "primary", "Bear": "danger", "Bull": "success"}


def render_btc_analysis_html(card: BtcAnalysisCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="📊",
        title="BTC ANALYSIS",
        asset=card.asset,
        badge=format_usd(card.current_price),
        badge_variant="info",
    )

    # TLDR grid
    body = kv_grid(
        [
            ("Sentiment", f"{card.sentiment_score:.1f}/10"),
            ("Dominance", f"{card.dominance_pct:.0f}%"),
            ("RSI (Daily)", f"{card.rsi_daily:.1f}"),
            ("Mood", f"{card.mood_score}/100 {card.mood_label}"),
        ],
        columns=4,
    )

    # Key levels
    levels_html = ""
    for level in card.key_levels:
        css_class = f"rx-level rx-level--{level.level_type}"
        levels_html += (
            f'<div class="{css_class}">'
            f'<span class="rx-level__price">{format_usd(level.price)}</span>'
            f'<span class="rx-level__label">{_esc(level.label)}</span>'
            f"</div>"
        )
    body += section("Key Levels", levels_html)

    # Scenarios
    scenario_html = ""
    for sc in card.scenarios:
        color = SCENARIO_COLORS.get(sc.name, "primary")
        scenario_html += (
            f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-sm);'
            f"padding:var(--rx-spacing-sm);background:var(--rx-color-bg-section);"
            f'border-radius:var(--rx-radius-sm);margin:var(--rx-spacing-xs) 0">'
            f'<div style="min-width:50px;text-align:center">'
            f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
            f'font-family:var(--rx-font-mono);color:var(--rx-color-{color})">'
            f"{sc.probability_pct}%</div>"
            f"</div>"
            f"<div>"
            f'<div style="font-weight:var(--rx-font-weight-semibold)">{_esc(sc.name)}</div>'
            f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary)">'
            f"{_esc(sc.description)}</div>"
            f"</div>"
            f"</div>"
        )
    body += section("Scenarios", scenario_html)

    meta = CardMeta(
        confidence=card.meta.confidence,
        updated_ago=card.meta.updated_ago,
    )

    widget = WidgetCard(
        widget_type="BTC_ANALYSIS",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
