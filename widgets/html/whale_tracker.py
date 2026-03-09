"""HTML Widget: Whale Tracker — supply distribution + whale movements."""

from __future__ import annotations

from models.widgets import WhaleTrackerCard
from widgets.html.actions import ActionGroup, callback_action
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    gauge_bar,
    section,
)

TIER_EMOJIS = {"Whales": "🐋", "Sharks": "🦈", "Fish": "🐟", "Shrimp": "🦐"}
SIGNAL_ICONS = {"warning": "⚠️", "check": "🔒", "question": "❓"}


def render_whale_tracker_html(card: WhaleTrackerCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="🐋",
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
            tier.pct,
            100,
            variant="primary",
            label=f"{emoji} {tier.label} ({tier.range_label})",
        )
    body = section("Supply Distribution", dist_rows)

    # Net flow (compact table for consistent row density)
    net = card.net_flow_24h
    sign = "+" if net >= 0 else ""
    net_cls = "rx-num--success" if net >= 0 else "rx-num--danger"
    flow_html = (
        '<table class="rx-table rx-table--compact rx-table--whale-flow">'
        "<tbody>"
        f'<tr><td>Inflow 24h</td>'
        f'<td class="rx-cell--num rx-num--success">+{format_usd(card.inflow_24h)}</td></tr>'
        f'<tr><td>Outflow 24h</td>'
        f'<td class="rx-cell--num rx-num--danger">-{format_usd(abs(card.outflow_24h))}</td></tr>'
        f'<tr><td>Net Flow</td><td class="rx-cell--num {net_cls}">{sign}{format_usd(net)}</td></tr>'
        "</tbody></table>"
    )
    body += section("24h Flow", flow_html)

    # Notable transactions
    tx_html = (
        '<table class="rx-table rx-table--compact rx-table--whale-tx">'
        "<thead><tr><th>Wallet</th><th>Route</th><th>Amount</th><th>Signal</th></tr></thead><tbody>"
    )
    for tx in card.notable_txs[:5]:
        icon = SIGNAL_ICONS.get(tx.signal_icon, "")
        signal_cls = (
            "success"
            if "accum" in tx.signal.lower()
            else ("danger" if "sell" in tx.signal.lower() else "warning")
        )
        tx_html += (
            f"<tr>"
            f'<td class="rx-cell--mono">{_esc(tx.address_short)}</td>'
            f"<td>{icon} {_esc(tx.destination)}</td>"
            f'<td class="rx-cell--num">{format_usd(tx.amount_usd)}</td>'
            f'<td><span class="rx-tag rx-tag--{signal_cls}">{_esc(tx.signal)}</span></td>'
            f"</tr>"
        )
    tx_html += "</tbody></table>"
    body += section("Notable Transactions", tx_html)

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)
    actions = ActionGroup(
        actions=[
            callback_action("View All Whales", "show whales detailed", icon="🐋"),
        ]
    )

    widget = WidgetCard(
        widget_type="WHALE_TRACKER",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
