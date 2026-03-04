"""Widget: News + On-chain Event — inline event cards (markdown)."""

from __future__ import annotations

from models.widgets import NewsCard, OnchainEventCard


def render_news(card: NewsCard, age: str = "") -> str:
    """Render a news card as markdown."""
    time_label = age or card.meta.updated_ago or ""
    time_str = f" ({time_label})" if time_label else ""

    assets_str = ""
    if card.assets:
        assets_str = " | " + ", ".join(f"${a}" for a in card.assets)

    return (
        f"**{card.source or 'NEWS'}** — Impact: {card.impact.title()}{time_str}\n\n"
        f"{card.headline}{assets_str}"
    )


def render_onchain_event(card: OnchainEventCard, age: str = "") -> str:
    """Render an on-chain whale alert as markdown."""
    time_label = age or card.meta.updated_ago or ""
    time_str = f" ({time_label})" if time_label else ""

    amount_str = (
        f"${card.amount_usd / 1e6:.1f}M" if card.amount_usd >= 1e6 else f"${card.amount_usd:,.0f}"
    )

    lines = [f"**WHALE ALERT** — {card.asset}{time_str}\n"]
    lines.append(f"{amount_str} — {card.description}")

    if card.context:
        lines.append(f"\n> {card.context}")

    return "\n".join(lines)
