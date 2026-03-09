"""HTML Widget: Flow Pressure — real-time buy/sell flow visualization."""

from __future__ import annotations

from models.widgets import FlowPressureCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    split_bar,
    tag,
)


def render_flow_pressure_html(card: FlowPressureCard, include_styles: bool = True) -> str:
    bias_map = {
        "bullish": ("BUY DOMINANT", "buy"),
        "bearish": ("SELL DOMINANT", "sell"),
        "neutral": ("BALANCED", "neutral"),
    }
    bias_label, badge_variant = bias_map.get(card.overall_bias, ("BALANCED", "neutral"))

    header = CardHeader(
        icon="🌊",
        title="FLOW PRESSURE",
        asset=card.asset,
        badge=bias_label,
        badge_variant=badge_variant,
    )

    # Strength gauge
    body = (
        f'<div style="text-align:center;margin-bottom:var(--rx-spacing-md)">'
        f'<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Bias Strength</span>"
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'font-family:var(--rx-font-mono)">{card.bias_strength}/100</div>'
        f"</div>"
    )

    # Flow table
    table = (
        '<table class="rx-table rx-table--compact rx-table--flow">'
        "<thead><tr>"
        "<th>TF</th><th>Buy/Sell</th><th>Net Flow</th>"
        "</tr></thead><tbody>"
    )

    for f in card.flows:
        net_color = "var(--rx-color-buy)" if f.net_flow >= 0 else "var(--rx-color-sell)"
        net_sign = "+" if f.net_flow >= 0 else ""
        table += (
            f"<tr>"
            f"<td class=\"rx-cell--mono\">{_esc(f.timeframe)}</td>"
            f"<td class=\"rx-cell--split\">"
            f"{split_bar(f.buy_pct, f.sell_pct, f'{f.buy_pct:.0f}%', f'{f.sell_pct:.0f}%')}"
            f"</td>"
            f'<td class="rx-cell--num" style="color:{net_color}">'
            f"{net_sign}{format_usd(f.net_flow)}</td>"
            f"</tr>"
        )

    table += "</tbody></table>"
    body += table

    # Large orders
    body += (
        f'<div style="display:flex;justify-content:space-between;margin-top:var(--rx-spacing-md);'
        f'padding-top:var(--rx-spacing-sm);border-top:1px solid var(--rx-color-border-subtle)">'
        f'<span style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary)">'
        f"Large Orders</span>"
        f"<span>{tag(f'Buy {card.large_orders_buy}', 'success')} "
        f"{tag(f'Sell {card.large_orders_sell}', 'danger')}</span>"
        f"</div>"
    )

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)

    widget = WidgetCard(
        widget_type="FLOW_PRESSURE",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
