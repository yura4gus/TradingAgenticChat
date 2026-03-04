"""HTML Widget: Orders Status — pending/filled/cancelled orders overview."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.actions import ActionGroup, ActionVariant, callback_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_usd,
    tag,
)


@dataclass
class OrderInfo:
    """Single order info for the orders status widget."""

    order_id: str = ""
    order_type: str = ""  # "entry", "stop", "tp1", "tp2"
    asset: str = ""
    side: str = "buy"
    price: float = 0
    filled_pct: float = 0
    status: str = "pending"  # pending, partially_filled, filled, cancelled, error
    linked_sl: float = 0
    linked_tp: float = 0


@dataclass
class OrdersStatusData:
    """Data for the orders status widget (use case #6)."""

    asset: str = ""
    orders: list[OrderInfo] = field(default_factory=list)
    total_pending: int = 0
    total_filled: int = 0
    avg_fill_price: float = 0


def render_orders_status_html(data: OrdersStatusData, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="📋",
        title="ORDERS STATUS",
        asset=data.asset,
        badge=f"{data.total_pending} pending",
        badge_variant="info" if data.total_pending else "neutral",
    )

    # Summary
    body = (
        f'<div style="display:flex;justify-content:space-around;'
        f"padding:var(--rx-spacing-md);background:var(--rx-color-bg-section);"
        f'border-radius:var(--rx-radius-sm);margin-bottom:var(--rx-spacing-md)">'
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-warning)">{data.total_pending}</div>'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Pending</div></div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-success)">{data.total_filled}</div>'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Filled</div></div>"
    )
    if data.avg_fill_price > 0:
        body += (
            f'<div style="text-align:center">'
            f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
            f'font-family:var(--rx-font-mono)">{format_usd(data.avg_fill_price, compact=False)}'
            f"</div>"
            f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
            f"Avg Fill</div></div>"
        )
    body += "</div>"

    # Orders table
    if data.orders:
        table = (
            '<table class="rx-table">'
            "<thead><tr><th>Type</th><th>Side</th><th>Price</th>"
            "<th>Fill</th><th>Status</th></tr></thead>"
            "<tbody>"
        )
        for o in data.orders:
            status_variant = {
                "pending": "warning",
                "partially_filled": "info",
                "filled": "success",
                "cancelled": "neutral",
                "error": "danger",
            }.get(o.status, "neutral")
            side_variant = "success" if o.side == "buy" else "danger"
            table += (
                f"<tr>"
                f"<td>{_esc(o.order_type)}</td>"
                f"<td>{tag(o.side.upper(), side_variant)}</td>"
                f'<td style="font-family:var(--rx-font-mono)">'
                f"{format_usd(o.price, compact=False)}</td>"
                f"<td>{o.filled_pct:.0f}%</td>"
                f"<td>{tag(o.status, status_variant)}</td>"
                f"</tr>"
            )
        table += "</tbody></table>"
        body += table

    actions = ActionGroup(
        actions=[
            callback_action(
                "Cancel All", f"cancel all {data.asset}", variant=ActionVariant.DANGER, icon="❌"
            ),
            callback_action("Refresh", f"orders {data.asset}", icon="🔄"),
        ]
    )

    widget = WidgetCard(
        widget_type="ORDERS_STATUS",
        header=header,
        body_html=body,
        actions=actions,
        asset=data.asset,
    )
    return widget.to_html(include_styles=include_styles)
