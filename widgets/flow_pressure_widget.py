"""Flow Pressure widget — real-time buy/sell flow visualization."""

from __future__ import annotations

from models.widgets import FlowPressureCard


def render_flow_pressure(card: FlowPressureCard) -> str:
    bias_map = {"bullish": "BUY DOMINANT", "bearish": "SELL DOMINANT", "neutral": "BALANCED"}
    bias_label = bias_map.get(card.overall_bias, "BALANCED")

    lines = [
        f"### FLOW PRESSURE: {card.asset}\n",
        f"**{bias_label}** (strength: {card.bias_strength}/100)\n",
        f"| Timeframe | Buy | Sell | Net Flow |",
        f"|-----------|-----|------|----------|",
    ]

    for f in card.flows:
        bar_len = 10
        buy_bars = round(f.buy_pct / 100 * bar_len)
        sell_bars = bar_len - buy_bars
        bar = "=" * buy_bars + "." * sell_bars

        net = f"+${f.net_flow:,.0f}" if f.net_flow >= 0 else f"-${abs(f.net_flow):,.0f}"
        lines.append(
            f"| {f.timeframe} | {f.buy_pct:.0f}% [{bar}] {f.sell_pct:.0f}% | "
            f"${f.sell_volume:,.0f} | {net} |"
        )

    lines.append(
        f"\nLarge orders: Buy **{card.large_orders_buy}** / Sell **{card.large_orders_sell}**"
    )

    return "\n".join(lines)
