"""HTML Widget: Quick Stats — token overview at a glance."""

from __future__ import annotations

from models.widgets import QuickStatsCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    format_pct,
    format_usd,
    kv_grid,
)


def render_quick_stats_jinja2(card: QuickStatsCard, include_styles: bool = True) -> str:
    """Render quick stats widget using Jinja2 templates.

    This is the new template-based renderer. Once all widgets are migrated,
    the f-string ``render_quick_stats_html`` below will be removed.
    """
    from widgets.html.styles import base_styles as _get_base_styles
    from widgets.templates import render_template

    return render_template(
        "quick_stats.html.j2",
        card=card,
        widget_type="QUICK_STATS",
        asset=card.asset,
        data_source=card.meta.data_source,
        include_styles=include_styles,
        styles_css=_get_base_styles() if include_styles else "",
    )


def render_quick_stats_html(card: QuickStatsCard, include_styles: bool = True) -> str:
    change_variant = "buy" if card.change_24h_pct >= 0 else "sell"

    header = CardHeader(
        icon="⚡",
        title="QUICK STATS",
        asset=card.asset,
        badge=format_pct(card.change_24h_pct),
        badge_variant=change_variant,
    )

    body = (
        f'<div style="text-align:center;margin-bottom:var(--rx-spacing-md)">'
        f'<div style="font-size:var(--rx-font-size-2xl);font-weight:var(--rx-font-weight-bold);'
        f'font-family:var(--rx-font-mono)">{format_usd(card.price, compact=False)}</div>'
        f'<div style="color:var(--rx-color-{change_variant})">'
        f"{format_pct(card.change_24h_pct)} (24h)</div>"
        f"</div>"
    )

    body += kv_grid(
        [
            ("Volume 24h", format_usd(card.volume_24h)),
            ("Market Cap", format_usd(card.market_cap)),
            ("ATH", f"{format_usd(card.ath)} ({format_pct(card.ath_change_pct)})"),
            ("Rank", f"#{card.rank}"),
            ("Supply", f"{card.circulating_supply:,.0f}"),
            ("FDV", format_usd(card.fdv)),
        ],
        columns=3,
    )

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)

    widget = WidgetCard(
        widget_type="QUICK_STATS",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
