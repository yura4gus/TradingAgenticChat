"""HTML Widget: Trade Receipt — post-execution confirmation report."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_usd,
    kv_grid,
    section,
)


@dataclass
class TradeReceiptData:
    """Data for the trade receipt widget (use case #17)."""

    asset: str = ""
    side: str = "buy"
    avg_fill_price: float = 0
    filled_qty: float = 0
    total_cost_usd: float = 0
    stop_loss: float = 0
    take_profits: list[dict] = field(default_factory=list)  # [{price, label}]
    unrealized_pnl: float = 0
    unrealized_pnl_pct: float = 0
    position_id: str = ""
    review_conditions: list[str] = field(default_factory=list)


def render_trade_receipt_html(data: TradeReceiptData, include_styles: bool = True) -> str:
    side_variant = "buy" if data.side == "buy" else "sell"
    _pnl_variant = "success" if data.unrealized_pnl >= 0 else "danger"  # noqa: F841
    pnl_sign = "+" if data.unrealized_pnl >= 0 else ""

    header = CardHeader(
        icon="🧾",
        title="TRADE RECEIPT",
        asset=data.asset,
        badge=f"{data.side.upper()} FILLED",
        badge_variant=side_variant,
    )

    body = kv_grid(
        [
            ("Avg Fill", format_usd(data.avg_fill_price, compact=False)),
            ("Quantity", f"{data.filled_qty:.4f}"),
            ("Total Cost", format_usd(data.total_cost_usd)),
            (
                "Current PnL",
                f"{pnl_sign}{format_usd(data.unrealized_pnl)} "
                f"({pnl_sign}{data.unrealized_pnl_pct:.1f}%)",
            ),
        ],
        columns=2,
    )

    # Active levels
    levels_html = ""
    levels_html += (
        f'<div style="padding:var(--rx-spacing-sm);background:var(--rx-color-danger-bg);'
        f"border-radius:var(--rx-radius-sm);border-left:3px solid var(--rx-color-danger);"
        f'margin:var(--rx-spacing-xs) 0">'
        f'<span style="font-weight:var(--rx-font-weight-semibold);color:var(--rx-color-danger)">'
        f"Stop Loss</span>"
        f'<span style="float:right;font-family:var(--rx-font-mono)">'
        f"{format_usd(data.stop_loss, compact=False)}</span>"
        f"</div>"
    )
    for tp in data.take_profits:
        levels_html += (
            f'<div style="padding:var(--rx-spacing-sm);background:var(--rx-color-success-bg);'
            f"border-radius:var(--rx-radius-sm);border-left:3px solid var(--rx-color-success);"
            f'margin:var(--rx-spacing-xs) 0">'
            f'<span style="font-weight:var(--rx-font-weight-semibold);'
            f'color:var(--rx-color-success)">{tp.get("label", "TP")}</span>'
            f'<span style="float:right;font-family:var(--rx-font-mono)">'
            f"{format_usd(tp.get('price', 0), compact=False)}</span>"
            f"</div>"
        )
    body += section("Active Levels", levels_html)

    # Review conditions
    if data.review_conditions:
        cond_html = ""
        for c in data.review_conditions:
            cond_html += (
                f'<div style="font-size:var(--rx-font-size-sm);padding:var(--rx-spacing-xs) 0;'
                f'color:var(--rx-color-text-secondary)">\u2022 {_esc(c)}</div>'
            )
        body += section("Review Conditions", cond_html)

    widget = WidgetCard(
        widget_type="TRADE_RECEIPT",
        header=header,
        body_html=body,
        asset=data.asset,
        extra_data={"position-id": data.position_id},
    )
    return widget.to_html(include_styles=include_styles)
