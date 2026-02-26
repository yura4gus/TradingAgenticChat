"""HTML Widget: Whale Tracker — supply distribution + whale movements."""

from __future__ import annotations

from models.widgets import WhaleTrackerCard
from widgets.html.base import (
    CardHeader, CardMeta, WidgetCard, gauge_bar, section, stat_row, format_usd,
)
from widgets.html.actions import ActionGroup, callback_action


TIER_EMOJIS = {"Whales": "&#x1F40B;", "Sharks": "&#x1F988;", "Fish": "&#x1F41F;",
               "Shrimp": "&#x1F990;"}
SIGNAL_ICONS = {"warning": "&#x26A0;&#xFE0F;", "check": "&#x1F512;",
                "question": "&#x2753;"}


def render_whale_tracker_html(card: WhaleTrackerCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="&#x1F40B;",
        title="WHALE TRACKER",
        asset=card.asset,
        badge="Live",
        badge_variant="live",
    )

    # Supply distribution
    dist_rows = ""
    for tier in card.supply_distribution:
        emoji = TIER_EMOJIS.get(tier.label, "")
        dist_rows += gauge_bar(
            tier.pct, 100, variant="primary",
            label=f"{emoji} {tier.label} ({tier.range_label})",
        )
    body = section("Supply Distribution", dist_rows)

    # Net flow
    net = card.net_flow_24h
    net_variant = "success" if net >= 0 else "danger"
    flow_html = ""
    flow_html += stat_row("Inflow 24h", f"+{format_usd(card.inflow_24h)}", variant="success")
    flow_html += stat_row("Outflow 24h", f"-{format_usd(abs(card.outflow_24h))}", variant="danger")
    sign = "+" if net >= 0 else ""
    flow_html += stat_row("Net Flow", f"{sign}{format_usd(net)}", variant=net_variant)
    body += section("24h Flow", flow_html)

    # Notable transactions
    tx_html = ""
    for tx in card.notable_txs[:5]:
        icon = SIGNAL_ICONS.get(tx.signal_icon, "")
        signal_cls = "success" if "accum" in tx.signal.lower() else (
            "danger" if "sell" in tx.signal.lower() else "warning"
        )
        tx_html += (
            f'<div class="rx-tx">'
            f'<span class="rx-tx__icon">{icon}</span>'
            f'<div class="rx-tx__details">'
            f'<span class="rx-tx__address">{tx.address_short}</span>'
            f' &rarr; {tx.destination}'
            f'</div>'
            f'<span class="rx-tx__amount">{format_usd(tx.amount_usd)}</span>'
            f'<span class="rx-tag rx-tag--{signal_cls}">{tx.signal}</span>'
            f'</div>'
        )
    body += section("Notable Transactions", tx_html)

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)
    actions = ActionGroup(actions=[
        callback_action("View All Whales", "show whales detailed", icon="&#x1F40B;"),
    ])

    widget = WidgetCard(
        widget_type="WHALE_TRACKER",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        asset=card.asset,
    )
    return widget.to_html(include_styles=include_styles)
