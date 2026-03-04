"""Widget: Trade Receipt — post-execution confirmation (markdown)."""

from __future__ import annotations

from widgets.html.trade_receipt import TradeReceiptData


def render_trade_receipt(data: TradeReceiptData) -> str:
    """Render a trade receipt as markdown."""
    side_label = data.side.upper()
    pnl_sign = "+" if data.unrealized_pnl >= 0 else ""

    lines = [
        f"## TRADE RECEIPT — {data.asset} {side_label} FILLED\n",
        "| Parameter | Value |",
        "|---|---|",
        f"| Avg Fill | ${data.avg_fill_price:,.2f} |",
        f"| Quantity | {data.filled_qty:.4f} |",
        f"| Total Cost | ${data.total_cost_usd:,.2f} |",
        f"| Current PnL | {pnl_sign}${data.unrealized_pnl:,.2f}"
        f" ({pnl_sign}{data.unrealized_pnl_pct:.1f}%) |",
        "\n### Active Levels\n",
        f"- **Stop Loss:** ${data.stop_loss:,.2f}",
    ]

    for tp in data.take_profits:
        label = tp.get("label", "TP")
        price = tp.get("price", 0)
        lines.append(f"- **{label}:** ${price:,.2f}")

    if data.review_conditions:
        lines.append("\n### Review Conditions\n")
        for c in data.review_conditions:
            lines.append(f"- {c}")

    return "\n".join(lines)
