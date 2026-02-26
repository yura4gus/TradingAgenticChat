"""HTML Widget: Setup Card — V7.0 primary trade setup with entry/SL/TP."""

from __future__ import annotations

from models.trade_plan import TradePlan
from models.user_profile import UserProfile
from widgets.html.base import (
    CardHeader, CardMeta, WidgetCard, section, stat_row, kv_grid,
    format_usd, format_pct, tag,
)
from widgets.html.actions import ActionGroup, execute_action, callback_action


def render_setup_card_html(plan: TradePlan, profile: UserProfile | None = None,
                           include_styles: bool = True) -> str:
    side_label = "BUY" if plan.side.value == "buy" else "SELL"
    side_variant = "buy" if plan.side.value == "buy" else "sell"
    avg_entry = plan.avg_entry_price()

    header = CardHeader(
        icon="&#x1F4C8;",
        title="SETUP",
        asset=plan.asset,
        badge=f"{side_label} | {plan.timeframe}",
        badge_variant=side_variant,
        subtitle=f"R:R {plan.expected_rr:.1f}x",
    )

    # Price + thesis hero
    body = (
        f'<div style="padding:var(--rx-spacing-md);background:var(--rx-color-bg-section);'
        f'border-radius:var(--rx-radius-sm);margin-bottom:var(--rx-spacing-md)">'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'font-family:var(--rx-font-mono)">{format_usd(avg_entry, compact=False)}</div>'
        f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary);'
        f'margin-top:var(--rx-spacing-xs)">&#x1F4A1; {plan.thesis}</div>'
        f'</div>'
    )

    # Entry / Stop / TP grid
    # Entries
    entry_html = ""
    if len(plan.entries) == 1:
        entry_html = stat_row("Entry", format_usd(plan.entries[0].price, compact=False))
    else:
        for i, entry in enumerate(plan.entries, 1):
            entry_html += stat_row(
                f"Tranche {i} ({entry.size_pct:.0f}%)",
                format_usd(entry.price, compact=False),
            )
        entry_html += stat_row("Avg Entry", format_usd(avg_entry, compact=False))
    body += section("Entry", entry_html)

    # Stop-loss
    sl_pct = abs(plan.stop_loss - avg_entry) / avg_entry * 100 if avg_entry > 0 else 0
    sl_html = (
        f'<div style="display:flex;align-items:center;justify-content:space-between;'
        f'padding:var(--rx-spacing-sm);background:var(--rx-color-danger-bg);'
        f'border-radius:var(--rx-radius-sm);border-left:3px solid var(--rx-color-danger)">'
        f'<span style="font-weight:var(--rx-font-weight-semibold);color:var(--rx-color-danger)">'
        f'STOP</span>'
        f'<span style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold)">'
        f'{format_usd(plan.stop_loss, compact=False)} (-{sl_pct:.1f}%)</span>'
        f'</div>'
    )
    body += sl_html

    # Take-profits
    tp_html = ""
    for tp in plan.take_profits:
        tp_pct = abs(tp.price - avg_entry) / avg_entry * 100 if avg_entry > 0 else 0
        tp_html += (
            f'<div style="display:flex;align-items:center;justify-content:space-between;'
            f'padding:var(--rx-spacing-xs) var(--rx-spacing-sm);'
            f'border-bottom:1px solid var(--rx-color-border-subtle)">'
            f'<span>{tag(tp.label, "success")}</span>'
            f'<span style="font-family:var(--rx-font-mono)">'
            f'{format_usd(tp.price, compact=False)} (+{tp_pct:.1f}%)</span>'
            f'<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
            f'close {tp.close_pct:.0f}%</span>'
            f'</div>'
        )
    body += section("Take Profits", tp_html)

    # Risk management
    rm_items = [
        ("Allocation", f"{plan.allocation_pct:.1f}%"),
        ("Risk Units", f"{plan.allocation_risk_units:.1f}%"),
    ]
    if profile:
        rm_items.append(("Max Position", f"{profile.risk_config.max_position_size_pct:.0f}%"))
        rm_items.append(("Stop Type", profile.risk_config.stop_loss_type))
    body += section("Risk Management", kv_grid(rm_items, columns=2))

    # Invalidation
    body += (
        f'<div class="rx-alert rx-alert--warning">'
        f'<span>&#x26A0;&#xFE0F;</span>'
        f'<div>'
        f'<div style="font-weight:var(--rx-font-weight-semibold)">Invalidation</div>'
        f'<div style="font-size:var(--rx-font-size-sm)">{plan.invalidation}</div>'
        f'</div>'
        f'</div>'
    )

    # Cancel conditions
    if plan.cancel_conditions:
        conditions_html = ""
        for cond in plan.cancel_conditions:
            conditions_html += (
                f'<div style="font-size:var(--rx-font-size-sm);'
                f'padding:var(--rx-spacing-xs) 0;color:var(--rx-color-text-secondary)">'
                f'&#x2022; {cond}</div>'
            )
        body += section("Auto-Cancel If", conditions_html)

    actions = ActionGroup(actions=[
        callback_action("Modify", f"modify plan {plan.plan_id}", icon="&#x2699;&#xFE0F;"),
        execute_action("Apply to Order", plan.plan_id, icon="&#x1F680;"),
    ])

    widget = WidgetCard(
        widget_type="SETUP",
        header=header,
        body_html=body,
        actions=actions,
        asset=plan.asset,
        extra_data={"plan-id": plan.plan_id, "side": plan.side.value},
    )
    return widget.to_html(include_styles=include_styles)
