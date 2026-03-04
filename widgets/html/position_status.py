"""HTML Widget: Position Status — live position with orders and risk."""

from __future__ import annotations

from models.position import Position
from widgets.html.actions import ActionGroup, ActionVariant, callback_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_usd,
    section,
    tag,
)


def render_position_status_html(position: Position, include_styles: bool = True) -> str:
    _side_variant = "buy" if position.side == "buy" else "sell"  # noqa: F841
    pnl_variant = "success" if position.unrealized_pnl >= 0 else "danger"
    pnl_sign = "+" if position.unrealized_pnl >= 0 else ""

    header = CardHeader(
        icon="📊",
        title="POSITION",
        asset=position.asset,
        badge=position.status.value.upper(),
        badge_variant=(
            "live"
            if position.status.value == "open"
            else "info"
            if position.status.value == "pending"
            else "neutral"
        ),
    )

    # PnL hero
    body = (
        f'<div style="display:flex;justify-content:space-around;'
        f"padding:var(--rx-spacing-md);background:var(--rx-color-bg-section);"
        f'border-radius:var(--rx-radius-sm);margin-bottom:var(--rx-spacing-md)">'
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Entry Avg</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold)">'
        f"{format_usd(position.entry_avg, compact=False)}</div>"
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Current</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold)">'
        f"{format_usd(position.current_price, compact=False)}</div>"
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Unrealized PnL</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-{pnl_variant})">'
        f"{pnl_sign}{format_usd(position.unrealized_pnl)} "
        f"({pnl_sign}{position.unrealized_pnl_pct:.1f}%)</div>"
        f"</div>"
        f"</div>"
    )

    # Orders table
    if position.orders:
        table = (
            '<table class="rx-table">'
            "<thead><tr><th>Type</th><th>Price</th><th>Status</th></tr></thead>"
            "<tbody>"
        )
        for order in position.orders:
            status_variant = {
                "placed": "info",
                "filled": "success",
                "partially_filled": "warning",
                "cancelled": "neutral",
                "error": "danger",
            }.get(order.status.value, "neutral")
            table += (
                f"<tr>"
                f"<td>{_esc(order.order_type)}</td>"
                f'<td style="font-family:var(--rx-font-mono)">'
                f"{format_usd(order.price, compact=False)}</td>"
                f"<td>{tag(order.status.value, status_variant)}</td>"
                f"</tr>"
            )
        table += "</tbody></table>"
        body += section("Orders", table)

    # Risk warnings
    if position.risk_warnings:
        warnings_html = ""
        for w in position.risk_warnings:
            warnings_html += (
                f'<div class="rx-alert rx-alert--warning"><span>\u26a0\ufe0f</span>{_esc(w)}</div>'
            )
        body += section("Risk Warnings", warnings_html)

    # Suggestions
    if position.suggestions:
        sug_html = ""
        for s in position.suggestions:
            sug_html += (
                f'<div class="rx-alert rx-alert--info"><span>\U0001f4a1</span>{_esc(s)}</div>'
            )
        body += section("Suggestions", sug_html)

    actions = ActionGroup(
        actions=[
            callback_action("Move Stop", f"move stop {position.position_id}", icon="🛡️"),
            callback_action("Partial Close", f"partial close {position.position_id}", icon="✂️"),
            callback_action(
                "Close All",
                f"close {position.position_id}",
                variant=ActionVariant.DANGER,
                icon="❌",
            ),
        ]
    )

    widget = WidgetCard(
        widget_type="POSITION_STATUS",
        header=header,
        body_html=body,
        actions=actions,
        asset=position.asset,
        extra_data={"position-id": position.position_id},
    )
    return widget.to_html(include_styles=include_styles)
