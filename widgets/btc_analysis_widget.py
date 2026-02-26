"""Widget: BTC Analysis (CMC-style comprehensive).

Full analysis report with TLDR, mood, key levels, and scenarios.
"""

from __future__ import annotations

from models.widgets import BtcAnalysisCard


def render_btc_analysis(card: BtcAnalysisCard) -> str:
    """Render a comprehensive BTC analysis widget."""

    # Mood bar
    bar_filled = card.mood_score // 5
    bar_empty = 20 - bar_filled
    mood_bar = "=" * bar_filled + "-" * bar_empty

    # Key levels
    resistance_lines = []
    support_lines = []
    current_line = ""
    for level in card.key_levels:
        formatted = f"${level.price:,.0f} --- {level.label}"
        if level.level_type == "resistance":
            resistance_lines.append(f"| | {formatted} |")
        elif level.level_type == "current":
            current_line = f"| **>>>** | **${level.price:,.0f}** Current |"
        else:
            support_lines.append(f"| | {formatted} |")

    levels_table = "\n".join(
        ["| | **Resistance** |"]
        + resistance_lines
        + ["|---|---|", current_line, "|---|---|", "| | **Support** |"]
        + support_lines
    )

    # Scenarios
    scenario_rows = []
    for s in card.scenarios:
        scenario_rows.append(
            f"| {s.emoji} {s.name} ({s.probability_pct}%) | {s.description} |"
        )
    scenarios_table = "\n".join(scenario_rows) if scenario_rows else "| — | — |"

    conf = card.meta.confidence
    conf_label = "High" if conf >= 70 else "Medium" if conf >= 40 else "Low"

    return f"""\
## {card.asset} ANALYSIS — Full Report

### TLDR

| Metric | Value |
|---|---|
| Sentiment | {card.sentiment_score}/10 |
| Dominance | {card.dominance_pct}% |
| RSI (daily) | {card.rsi_daily} |

### Market Mood

[{mood_bar}] **{card.mood_score}/100** — {card.mood_label}

### Key Levels

{levels_table}

### Scenarios

| Scenario | Description |
|---|---|
{scenarios_table}

Confidence: {conf_label} ({conf}/100)"""
