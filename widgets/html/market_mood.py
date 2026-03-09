"""HTML Widget: Market Mood — sentiment scale with fear/greed signals."""

from __future__ import annotations

from models.widgets import MarketMoodCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_pct,
    section,
    stat_row,
)


def render_market_mood_html(card: MarketMoodCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="🎭",
        title="MARKET MOOD",
        asset=card.asset,
        badge=card.meta.updated_ago if card.meta.updated_ago else card.meta.data_source or "—",
        badge_variant="live" if card.meta.data_source in ("mcp", "llm") else "neutral",
    )

    score = card.mood.score
    marker_pct = min(100, max(0, score))

    # Sentiment scale
    body = (
        '<div class="rx-sentiment-scale">'
        '<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-fear-extreme)">'
        "Extreme Fear</span>"
        '<div class="rx-sentiment-scale__track">'
        f'<div class="rx-sentiment-scale__marker" style="left:{marker_pct}%"></div>'
        "</div>"
        '<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-greed-extreme)">'
        "Extreme Greed</span>"
        "</div>"
        f'<div style="text-align:center;margin:var(--rx-spacing-sm) 0">'
        f'<span style="font-size:var(--rx-font-size-2xl);font-weight:var(--rx-font-weight-bold);'
        f'font-family:var(--rx-font-mono)">{score}</span>'
        f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary);'
        f'text-transform:uppercase;letter-spacing:0.1em">{_esc(card.mood.label)}</div>'
        f"</div>"
    )

    # Trend
    if card.mood.trend_7d:
        t = card.mood.trend_7d
        sign = "+" if t.delta >= 0 else ""
        body += (
            f'<div style="text-align:center;font-size:var(--rx-font-size-xs);'
            f'color:var(--rx-color-text-muted);margin-bottom:var(--rx-spacing-md)">'
            f"7D: {t.from_score} → {t.to} ({sign}{t.delta})</div>"
        )

    # Fear signals
    fear_rows = ""
    for s in card.signals.get("fear", []):
        fear_rows += stat_row(s.indicator, s.value, variant="danger")

    greed_rows = ""
    for s in card.signals.get("greed", []):
        greed_rows += stat_row(s.indicator, s.value, variant="success")

    body += (
        '<div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--rx-spacing-lg)">'
        f"{section('📉 Fear Signals', fear_rows)}"
        f"{section('📈 Greed Signals', greed_rows)}"
        "</div>"
    )

    # Components
    if card.components:
        c = card.components
        comp_items = []
        comp_items.append(stat_row("Social Sentiment", str(c.social_sentiment)))
        comp_items.append(stat_row("Funding Rate", format_pct(c.funding_rate * 100)))
        if c.liquidations_24h > 0:
            liq_str = f"${c.liquidations_24h / 1e6:.0f}M"
            comp_items.append(stat_row("Liquidations 24h", liq_str))
        comp_items.append(stat_row("RSI (Daily)", f"{c.rsi_daily:.1f}"))
        if c.dominance is not None:
            comp_items.append(stat_row("Dominance", format_pct(c.dominance, with_sign=False)))
        body += section("Components", "".join(comp_items))

    meta = CardMeta(
        sources=card.meta.source_count,
        confidence=card.meta.confidence,
        updated_ago=card.meta.updated_ago,
    )

    widget = WidgetCard(
        widget_type="MARKET_MOOD",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )

    return widget.to_html(include_styles=include_styles)
