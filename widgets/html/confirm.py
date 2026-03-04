"""HTML Widget: Confirm — one-click trade confirmation dialog."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.actions import ActionGroup, ActionVariant, callback_action, execute_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    format_usd,
    stat_row,
    tag,
)


@dataclass
class ConfirmData:
    """Data for the confirm widget (use case #8)."""

    asset: str = ""
    side: str = "buy"
    entry_price: float = 0
    stop_loss: float = 0
    take_profits: list[dict] = field(default_factory=list)
    allocation_pct: float = 0
    allocation_usd: float = 0
    risk_reward: float = 0
    plan_id: str = ""


def render_confirm_html(data: ConfirmData, include_styles: bool = True) -> str:
    side_variant = "buy" if data.side == "buy" else "sell"

    header = CardHeader(
        icon="✅",
        title="CONFIRM ORDER",
        asset=data.asset,
        badge=data.side.upper(),
        badge_variant=side_variant,
    )

    # Trade summary
    sl_pct = (
        abs(data.stop_loss - data.entry_price) / data.entry_price * 100 if data.entry_price else 0
    )

    body = (
        '<div style="padding:var(--rx-spacing-lg);background:var(--rx-color-bg-section);'
        'border-radius:var(--rx-radius-sm);border:1px solid var(--rx-color-border)">'
    )
    body += stat_row("Asset", f"{data.asset} {tag(data.side.upper(), side_variant)}", raw=True)
    body += stat_row("Entry", format_usd(data.entry_price, compact=False))
    body += stat_row("Stop Loss", f"{format_usd(data.stop_loss, compact=False)} (-{sl_pct:.1f}%)")

    for tp in data.take_profits:
        body += stat_row(tp.get("label", "TP"), format_usd(tp.get("price", 0), compact=False))

    body += stat_row(
        "Allocation", f"{data.allocation_pct:.1f}% ({format_usd(data.allocation_usd)})"
    )
    body += stat_row("R:R", f"{data.risk_reward:.1f}x")
    body += "</div>"

    # Warning
    body += (
        '<div class="rx-alert rx-alert--warning" style="margin-top:var(--rx-spacing-md)">'
        "<span>⚠️</span>"
        '<div style="font-size:var(--rx-font-size-sm)">'
        "This will place real orders. Review the parameters above before confirming."
        "</div>"
        "</div>"
    )

    actions = ActionGroup(
        actions=[
            callback_action("Cancel", "cancel order", variant=ActionVariant.GHOST, icon="❌"),
            execute_action("Confirm & Execute", data.plan_id, icon="🚀"),
        ],
        layout="spread",
    )

    widget = WidgetCard(
        widget_type="CONFIRM",
        header=header,
        body_html=body,
        actions=actions,
        asset=data.asset,
        extra_data={"plan-id": data.plan_id},
    )
    return widget.to_html(include_styles=include_styles)
