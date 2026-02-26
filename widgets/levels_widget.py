"""Levels widget — key support/resistance levels."""

from __future__ import annotations

from models.widgets import LevelsCard


def render_levels(card: LevelsCard) -> str:
    lines = [
        f"### KEY LEVELS: {card.asset}\n",
        f"Current: **${card.current_price:,.2f}** | "
        f"Range: {card.range_pct:.1f}%\n",
    ]

    # Resistances (above price)
    resistances = [l for l in card.levels if l.level_type in ("resistance", "fibo") and l.price > card.current_price]
    resistances.sort(key=lambda l: l.price)

    # Supports (below price)
    supports = [l for l in card.levels if l.level_type in ("support", "fibo") and l.price < card.current_price]
    supports.sort(key=lambda l: l.price, reverse=True)

    if resistances:
        lines.append("**Resistance:**")
        for lvl in resistances[:4]:
            dist = ((lvl.price - card.current_price) / card.current_price) * 100
            strength_icon = {"strong": "***", "medium": "**", "weak": "*"}.get(lvl.strength, "")
            lines.append(
                f"  {lvl.label} — ${lvl.price:,.2f} (+{dist:.1f}%) "
                f"{strength_icon}{lvl.strength}{strength_icon} "
                f"{'[' + lvl.source + ']' if lvl.source else ''}"
            )

    lines.append(f"\n  >>> ${card.current_price:,.2f} <<<\n")

    if supports:
        lines.append("**Support:**")
        for lvl in supports[:4]:
            dist = ((card.current_price - lvl.price) / card.current_price) * 100
            strength_icon = {"strong": "***", "medium": "**", "weak": "*"}.get(lvl.strength, "")
            lines.append(
                f"  {lvl.label} — ${lvl.price:,.2f} (-{dist:.1f}%) "
                f"{strength_icon}{lvl.strength}{strength_icon} "
                f"{'[' + lvl.source + ']' if lvl.source else ''}"
            )

    lines.append(
        f"\nNearest S: **${card.nearest_support:,.2f}** | "
        f"Nearest R: **${card.nearest_resistance:,.2f}**"
    )

    return "\n".join(lines)
