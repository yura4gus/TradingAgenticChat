"""HTML Widget: Indicators — technical indicator summary."""

from __future__ import annotations

from models.widgets import IndicatorsCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    signal_dot,
    tag,
)

SIGNAL_MAP = {
    "buy": "success",
    "strong_buy": "success",
    "bullish": "success",
    "sell": "danger",
    "strong_sell": "danger",
    "bearish": "danger",
    "neutral": "neutral",
    "overbought": "warning",
    "oversold": "warning",
}


def render_indicators_html(card: IndicatorsCard, include_styles: bool = True) -> str:
    overall_variant = SIGNAL_MAP.get(card.overall_signal, "neutral")
    overall_label = card.overall_signal.upper().replace("_", " ")

    header = CardHeader(
        icon="📉",
        title="INDICATORS",
        asset=card.asset,
        badge=f"{card.timeframe} | {overall_label}",
        badge_variant=(
            "buy"
            if overall_variant == "success"
            else "sell"
            if overall_variant == "danger"
            else "info"
        ),
    )

    # Summary bar: buy/sell/neutral counts
    total = card.buy_count + card.sell_count + card.neutral_count
    buy_pct = (card.buy_count / total * 100) if total else 0
    sell_pct = (card.sell_count / total * 100) if total else 0
    neutral_pct = (card.neutral_count / total * 100) if total else 0

    body = (
        f'<div style="display:flex;gap:var(--rx-spacing-lg);justify-content:center;'
        f'margin-bottom:var(--rx-spacing-md)">'
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-buy)">{card.buy_count}</div>'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">Buy</div>'
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-neutral)">{card.neutral_count}</div>'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Neutral</div>"
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:var(--rx-color-sell)">{card.sell_count}</div>'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Sell</div>"
        f"</div>"
        f"</div>"
    )

    # Stacked bar
    body += (
        f'<div style="display:flex;height:6px;border-radius:var(--rx-radius-full);overflow:hidden;'
        f'margin-bottom:var(--rx-spacing-lg)">'
        f'<div style="width:{buy_pct:.0f}%;background:var(--rx-color-buy)"></div>'
        f'<div style="width:{neutral_pct:.0f}%;background:var(--rx-color-neutral)"></div>'
        f'<div style="width:{sell_pct:.0f}%;background:var(--rx-color-sell)"></div>'
        f"</div>"
    )

    # Indicators table
    table = (
        '<table class="rx-table">'
        "<thead><tr><th>Indicator</th><th>Value</th><th>Signal</th></tr></thead>"
        "<tbody>"
    )
    for ind in card.indicators:
        signal_variant = SIGNAL_MAP.get(ind.signal, "neutral")
        dot_class = (
            "bullish"
            if signal_variant == "success"
            else ("bearish" if signal_variant == "danger" else "neutral")
        )
        table += (
            f"<tr>"
            f'<td style="color:var(--rx-color-text-secondary)">{_esc(ind.name)}</td>'
            f"<td>{_esc(ind.value)}</td>"
            f"<td>{signal_dot(dot_class)} {tag(ind.signal, signal_variant)}</td>"
            f"</tr>"
        )
    table += "</tbody></table>"
    body += table

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)

    widget = WidgetCard(
        widget_type="INDICATORS",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
