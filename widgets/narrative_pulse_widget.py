"""Widget: Narrative Pulse.

Weekly narrative resonances + sector movement + suggested plays.
"""

from __future__ import annotations

from models.widgets import NarrativePulseCard


def render_narrative_pulse(card: NarrativePulseCard) -> str:
    """Render a narrative pulse widget."""

    # Catalyst
    source_info = ""
    if card.catalyst_source:
        source_info = f"Source: {card.catalyst_source}"
    if card.catalyst_mentions:
        source_info += f" | {card.catalyst_mentions} mentions"

    # Sector movers
    mover_rows = []
    for m in card.sector_movers:
        sign = "+" if m.change_pct >= 0 else ""
        bar_len = min(int(abs(m.change_pct)), 20)
        bar = "=" * bar_len + "-" * (20 - bar_len)
        mover_rows.append(
            f"| {m.symbol} | {sign}{m.change_pct}% | [{bar}] | {m.label} |"
        )
    movers_table = "\n".join(mover_rows) if mover_rows else "| — | — | — | — |"

    # Pattern & insight
    pattern_str = f"\n**Pattern:** {card.pattern}" if card.pattern else ""
    insight_str = f"\n**Insight:** {card.insight}" if card.insight else ""

    # Suggested play
    play_str = ""
    if card.suggested_play:
        play_str = f"\n**Suggested:** {card.suggested_play}"

    conf = f"Conf: {card.meta.confidence}" if card.meta.confidence else ""

    return f"""\
## NARRATIVE PULSE — {card.narrative}

### This Week's Catalyst

"{card.catalyst}"
{source_info}

### Sector Movement (7D)

| Token | Change | Performance | Role |
|---|---|---|---|
{movers_table}
{pattern_str}
{insight_str}
{play_str}

{conf}"""
