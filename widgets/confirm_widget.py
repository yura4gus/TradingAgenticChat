"""Widget: Confirm — one-click trade confirmation (markdown)."""

from __future__ import annotations

from widgets.html.confirm import ConfirmData


def render_confirm(data: ConfirmData) -> str:
    """Render a trade confirmation dialog as markdown."""
    side_label = data.side.upper()
    sl_pct = (
        abs(data.stop_loss - data.entry_price) / data.entry_price * 100
        if data.entry_price else 0
    )

    lines = [
        f"## CONFIRM ORDER — {data.asset} {side_label}\n",
        "| Parameter | Value |",
        "|---|---|",
        f"| Asset | {data.asset} ({side_label}) |",
        f"| Entry | ${data.entry_price:,.2f} |",
        f"| Stop Loss | ${data.stop_loss:,.2f} (-{sl_pct:.1f}%) |",
    ]

    for tp in data.take_profits:
        label = tp.get("label", "TP")
        price = tp.get("price", 0)
        lines.append(f"| {label} | ${price:,.2f} |")

    lines.append(f"| Allocation | {data.allocation_pct:.1f}% (${data.allocation_usd:,.0f}) |")
    lines.append(f"| R:R | {data.risk_reward:.1f}x |")

    lines.append(
        "\n> **Warning:** This will place real orders. "
        "Review the parameters above before confirming."
    )

    return "\n".join(lines)
