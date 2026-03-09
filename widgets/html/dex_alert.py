"""HTML Widget: DEX Alert — liquidity change / DEX event notifications."""

from __future__ import annotations

from models.widgets import DexAlertCard
from widgets.html.actions import ActionGroup, callback_action
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    stat_row,
    tag,
)


def render_dex_alert_html(card: DexAlertCard, include_styles: bool = True) -> str:
    """Render a DEX alert card as HTML."""
    # Determine severity based on liquidity change magnitude
    abs_change = abs(card.liquidity_change)
    if abs_change >= 1_000_000:
        severity = "high"
        badge_variant = "danger"
    elif abs_change >= 100_000:
        severity = "medium"
        badge_variant = "warning"
    else:
        severity = "low"
        badge_variant = "info"

    header = CardHeader(
        icon="🔔",
        title="DEX ALERT",
        badge=f"{severity.upper()}",
        badge_variant=badge_variant,
        asset=card.asset,
        subtitle=card.meta.updated_ago,
    )

    # Description
    body = (
        f'<div style="font-size:var(--rx-font-size-base);'
        f'line-height:1.6;margin-bottom:var(--rx-spacing-md)">'
        f"{_esc(card.description)}"
        f"</div>"
    )

    # Liquidity change stat
    if card.liquidity_change != 0:
        change_sign = "+" if card.liquidity_change > 0 else ""
        change_variant = "success" if card.liquidity_change > 0 else "danger"
        body += stat_row(
            "Liquidity Change",
            f"{change_sign}{format_usd(card.liquidity_change)}",
            variant=change_variant,
        )

    # Asset tag
    if card.asset:
        body += (
            f'<div style="margin-top:var(--rx-spacing-sm)">'
            f'{tag(f"${card.asset}", "info")}'
            f"</div>"
        )

    meta = CardMeta(
        sources=card.meta.source_count,
        confidence=card.meta.confidence,
        updated_ago=card.meta.updated_ago,
    )

    actions = ActionGroup(
        actions=[
            callback_action("View on DEX", f"dex {card.asset}", icon="🔗"),
        ]
    )

    widget = WidgetCard(
        widget_type="DEX_ALERT",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        asset=card.asset,
        data_source=card.meta.data_source,
        extra_classes=["rx-widget--inline"],
    )
    return widget.to_html(include_styles=include_styles)
