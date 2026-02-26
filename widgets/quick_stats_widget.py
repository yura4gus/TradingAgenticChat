"""Quick Stats widget — token overview at a glance."""

from __future__ import annotations

from models.widgets import QuickStatsCard


def render_quick_stats(card: QuickStatsCard) -> str:
    change_icon = "+" if card.change_24h_pct >= 0 else ""
    ath_icon = "+" if card.ath_change_pct >= 0 else ""

    return (
        f"### QUICK STATS: {card.asset}\n\n"
        f"| Metric | Value |\n"
        f"|--------|-------|\n"
        f"| Price | **${card.price:,.2f}** |\n"
        f"| 24h Change | {change_icon}{card.change_24h_pct:.1f}% |\n"
        f"| 24h Volume | ${card.volume_24h:,.0f} |\n"
        f"| Market Cap | ${card.market_cap:,.0f} |\n"
        f"| ATH | ${card.ath:,.2f} ({ath_icon}{card.ath_change_pct:.1f}%) |\n"
        f"| Rank | #{card.rank} |\n"
        f"| FDV | ${card.fdv:,.0f} |\n"
    )
