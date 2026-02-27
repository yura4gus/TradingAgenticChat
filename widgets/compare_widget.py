"""Widget: Compare — side-by-side asset comparison (markdown)."""

from __future__ import annotations

from widgets.html.compare import CompareData


def render_compare(data: CompareData) -> str:
    """Render a side-by-side asset comparison widget as markdown."""

    def _side(a):
        sign = "+" if a.change_24h_pct >= 0 else ""
        return (
            f"| Price | ${a.price:,.2f} |\n"
            f"| 24h | {sign}{a.change_24h_pct:.1f}% |\n"
            f"| Trend | {a.trend} |\n"
            f"| Smart Money | {a.smart_money_flow} |\n"
            f"| Risk | {a.risk_score}/100 |\n"
            f"| Verdict | {a.verdict} |"
        )

    lines = [
        f"## COMPARE: {data.asset_a.symbol} vs {data.asset_b.symbol}\n",
        f"### {data.asset_a.symbol}\n",
        "| Metric | Value |",
        "|---|---|",
        _side(data.asset_a),
        f"\n### {data.asset_b.symbol}\n",
        "| Metric | Value |",
        "|---|---|",
        _side(data.asset_b),
    ]

    if data.better_for_style:
        lines.append("\n### Better For\n")
        lines.append("| Style | Pick |")
        lines.append("|---|---|")
        for style, symbol in data.better_for_style.items():
            lines.append(f"| {style} | **{symbol}** |")

    if data.conclusion:
        lines.append(f"\n> {data.conclusion}")

    return "\n".join(lines)
