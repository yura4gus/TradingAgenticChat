"""Widget: Market Mood sentiment scale.

Visual sentiment indicator (0-100) with fear/greed signal breakdown.
"""

from __future__ import annotations

from models.widgets import MarketMoodCard


def render_market_mood(card: MarketMoodCard) -> str:
    """Render a market mood widget."""

    score = card.mood.score
    bar_filled = score // 5
    bar_empty = 20 - bar_filled
    bar = "=" * bar_filled + "-" * bar_empty

    # Fear signals
    fear_lines = ""
    for s in card.signals.get("fear", []):
        fear_lines += f"  - {s.indicator}: {s.value}\n"

    # Greed signals
    greed_lines = ""
    for s in card.signals.get("greed", []):
        greed_lines += f"  - {s.indicator}: {s.value}\n"

    # Trend
    trend_str = ""
    if card.mood.trend_7d:
        t = card.mood.trend_7d
        sign = "+" if t.delta >= 0 else ""
        trend_str = f"\n7D Trend: {t.from_score} -> {t.to} ({sign}{t.delta})"

    # Sources
    sources = ""
    if card.meta.source_count:
        sources = f"\n{card.meta.source_count} sources"
    if card.meta.updated_ago:
        sources += f" | Updated {card.meta.updated_ago}"

    return f"""\
## MARKET MOOD — {card.asset}

[{bar}] **{score}/100**
**{card.mood.label}** {card.mood.emoji}

| Fear Signals | Greed Signals |
|---|---|
{_side_by_side(fear_lines, greed_lines)}
{trend_str}
{sources}"""


def _side_by_side(left: str, right: str) -> str:
    """Format two signal columns side-by-side in a table."""
    left_items = [ln.strip() for ln in left.strip().split("\n") if ln.strip()]
    right_items = [r.strip() for r in right.strip().split("\n") if r.strip()]
    max_len = max(len(left_items), len(right_items), 1)

    rows = []
    for i in range(max_len):
        left_val = left_items[i] if i < len(left_items) else ""
        right_val = right_items[i] if i < len(right_items) else ""
        rows.append(f"| {left_val} | {right_val} |")
    return "\n".join(rows)
