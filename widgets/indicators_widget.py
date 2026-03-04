"""Indicators widget — technical indicator summary."""

from __future__ import annotations

from models.widgets import IndicatorsCard


def render_indicators(card: IndicatorsCard) -> str:
    signal_map = {
        "strong_buy": "STRONG BUY",
        "buy": "BUY",
        "neutral": "NEUTRAL",
        "sell": "SELL",
        "strong_sell": "STRONG SELL",
    }
    signal_label = signal_map.get(card.overall_signal, "NEUTRAL")

    lines = [
        f"### INDICATORS: {card.asset} ({card.timeframe})\n",
        f"**Overall: {signal_label}** "
        f"(Buy: {card.buy_count} / Neutral: {card.neutral_count} / Sell: {card.sell_count})\n",
        "| Indicator | Value | Signal |",
        "|-----------|-------|--------|",
    ]

    for ind in card.indicators:
        signal_icon = {
            "bullish": "+",
            "bearish": "-",
            "neutral": "~",
            "overbought": "!!",
            "oversold": "!!",
        }.get(ind.signal, "~")
        lines.append(f"| {ind.name} | {ind.value} | {signal_icon} {ind.signal} |")

    return "\n".join(lines)
