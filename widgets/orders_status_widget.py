"""Widget: Orders Status — pending/filled/cancelled orders overview (markdown)."""

from __future__ import annotations

from widgets.html.orders_status import OrdersStatusData


def render_orders_status(data: OrdersStatusData) -> str:
    """Render an orders status widget as markdown."""
    lines = [
        f"## ORDERS STATUS — {data.asset}\n",
        f"Pending: **{data.total_pending}** | Filled: **{data.total_filled}**",
    ]

    if data.avg_fill_price > 0:
        lines[-1] += f" | Avg Fill: **${data.avg_fill_price:,.2f}**"

    if data.orders:
        lines.append("\n| Type | Side | Price | Fill | Status |")
        lines.append("|---|---|---|---|---|")
        for o in data.orders:
            lines.append(
                f"| {o.order_type} | {o.side.upper()} | ${o.price:,.2f} | "
                f"{o.filled_pct:.0f}% | {o.status} |"
            )

    return "\n".join(lines)
