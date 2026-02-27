"""Widget: Idea Card — AI-suggested trade setup (markdown)."""

from __future__ import annotations

from widgets.html.idea_card import IdeaData


def render_idea_card(data: IdeaData) -> str:
    """Render a trade idea card as markdown."""
    side_label = data.side.upper()

    sl_pct = (
        abs(data.stop_loss - data.entry_price) / data.entry_price * 100
        if data.entry_price else 0
    )
    tp_pct = (
        abs(data.take_profit - data.entry_price) / data.entry_price * 100
        if data.entry_price else 0
    )

    lines = [
        f"### IDEA: {data.asset} {side_label} | {data.timeframe} | Conf: {data.confidence}%\n",
        "| | Price | % |",
        "|---|---|---|",
        f"| Entry | ${data.entry_price:,.2f} | — |",
        f"| Stop | ${data.stop_loss:,.2f} | -{sl_pct:.1f}% |",
        f"| Target | ${data.take_profit:,.2f} | +{tp_pct:.1f}% |",
        f"\n**R:R** {data.risk_reward:.1f}x",
    ]

    if data.thesis:
        lines.append(f"\n> {data.thesis}")

    if data.tags:
        lines.append(f"\nTags: {', '.join(data.tags)}")

    return "\n".join(lines)
