"""HTML Widgets: News Card + On-chain Event — inline event cards."""

from __future__ import annotations

from models.widgets import NewsCard, OnchainEventCard
from widgets.html.actions import ActionGroup, callback_action, navigate_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_usd,
    tag,
)


def render_news_html(card: NewsCard, age: str = "", include_styles: bool = True) -> str:
    impact_variant = {"high": "danger", "medium": "warning", "low": "neutral"}.get(
        card.impact, "neutral"
    )

    header = CardHeader(
        icon="📰",
        title=card.source or "NEWS",
        badge=f"Impact: {card.impact.title()}",
        badge_variant=impact_variant,
        subtitle=age or card.meta.updated_ago,
    )

    # Headline
    body = (
        f'<div style="font-size:var(--rx-font-size-base);'
        f'line-height:1.6;margin-bottom:var(--rx-spacing-md)">'
        f"{_esc(card.headline)}"
        f"</div>"
    )

    # Asset tags
    if card.assets:
        tags = " ".join(tag(f"${a}", "info") for a in card.assets)
        body += f'<div style="display:flex;gap:var(--rx-spacing-xs)">{tags}</div>'

    actions = ActionGroup(
        actions=[
            navigate_action(f"Open {card.assets[0]}", card.assets[0])
            if card.assets
            else callback_action("Show Details", "news details"),
        ]
    )

    widget = WidgetCard(
        widget_type="NEWS",
        header=header,
        body_html=body,
        actions=actions,
        data_source=card.meta.data_source,
        extra_classes=["rx-widget--inline"],
    )
    return widget.to_html(include_styles=include_styles)


def render_onchain_event_html(
    card: OnchainEventCard, age: str = "", include_styles: bool = True
) -> str:
    header = CardHeader(
        icon="🐋",
        title="WHALE ALERT",
        badge="Live",
        badge_variant="live",
        subtitle=age or card.meta.updated_ago,
    )

    body = (
        f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-md);'
        f'margin-bottom:var(--rx-spacing-sm)">'
        f'<span style="font-size:var(--rx-font-size-xl)">🐋</span>'
        f"<div>"
        f'<div style="font-weight:var(--rx-font-weight-bold);font-family:var(--rx-font-mono)">'
        f"{format_usd(card.amount_usd)}</div>"
        f'<div style="font-size:var(--rx-font-size-sm)">{_esc(card.description)}</div>'
        f"</div>"
        f"</div>"
    )

    if card.context:
        body += (
            f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary);'
            f"font-style:italic;padding:var(--rx-spacing-sm);"
            f'background:var(--rx-color-bg-section);border-radius:var(--rx-radius-sm)">'
            f"\u201c{_esc(card.context)}\u201d</div>"
        )

    actions = ActionGroup(
        actions=[
            callback_action("Show on Chart", f"chart {card.asset}", icon="📊"),
        ]
    )

    widget = WidgetCard(
        widget_type="ONCHAIN_EVENT",
        header=header,
        body_html=body,
        actions=actions,
        asset=card.asset,
        data_source=card.meta.data_source,
        extra_classes=["rx-widget--inline"],
    )
    return widget.to_html(include_styles=include_styles)
