"""Setup widget — V7.0 primary trade setup card.

The Setup Card is the main trade plan output in the V7.0 core flow.
It presents entry/stop/TPs plus risk management section and recommendation.
"""

from __future__ import annotations

from models.trade_plan import TradePlan
from models.user_profile import UserProfile


def render_setup_card(plan: TradePlan, profile: UserProfile | None = None) -> str:
    """Render V7.0 setup card — enhanced version of trade plan widget."""
    side_label = "LONG" if plan.side.value == "buy" else "SHORT"
    avg_entry = plan.avg_entry_price()

    lines = [
        f"### SETUP: {plan.asset} {side_label}\n",
        f"**Timeframe:** {plan.timeframe} | **R:R** {plan.expected_rr:.1f}x\n",
    ]

    # Entry section
    lines.append("**Entry:**")
    if len(plan.entries) == 1:
        lines.append(f"  ${plan.entries[0].price:,.2f}")
    else:
        for i, entry in enumerate(plan.entries, 1):
            lines.append(f"  Tranche {i}: ${entry.price:,.2f} ({entry.size_pct:.0f}%)")
        lines.append(f"  Avg: ${avg_entry:,.2f}")

    # Stop Loss
    if avg_entry > 0:
        sl_pct = abs(plan.stop_loss - avg_entry) / avg_entry * 100
    else:
        sl_pct = 0
    lines.append(f"\n**Stop Loss:** ${plan.stop_loss:,.2f} ({sl_pct:.1f}%)")

    # Take Profits
    lines.append("\n**Take Profits:**")
    for tp in plan.take_profits:
        if avg_entry > 0:
            tp_pct = abs(tp.price - avg_entry) / avg_entry * 100
        else:
            tp_pct = 0
        lines.append(f"  {tp.label}: ${tp.price:,.2f} (+{tp_pct:.1f}%) — close {tp.close_pct:.0f}%")

    # Risk Management section
    lines.append("\n---")
    lines.append("**Risk Management:**")
    lines.append(f"  Allocation: {plan.allocation_pct:.1f}% of portfolio")
    lines.append(f"  Risk Units: {plan.allocation_risk_units:.1f}%")

    if profile:
        lines.append(f"  Max Position: {profile.risk_config.max_position_size_pct:.0f}%")
        lines.append(f"  Stop Type: {profile.risk_config.stop_loss_type}")
        if profile.risk_config.trailing_stop:
            lines.append("  Trailing Stop: ON")

    # Thesis & Invalidation
    lines.append("\n---")
    lines.append(f"**Thesis:** {plan.thesis}")
    lines.append(f"\n**Invalidation:** {plan.invalidation}")

    # Cancel conditions
    if plan.cancel_conditions:
        lines.append("\n**Auto-Cancel If:**")
        for cond in plan.cancel_conditions:
            lines.append(f"  - {cond}")

    lines.append("\n---")
    lines.append("*Ready for execution. Confirm to send orders.*")

    return "\n".join(lines)
