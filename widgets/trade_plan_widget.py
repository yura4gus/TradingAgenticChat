"""Widget: Trade plan card.

Renders a structured trade plan as a visual widget with all execution details.
"""

from __future__ import annotations

from models.trade_plan import TradePlan


def render_trade_plan(plan: TradePlan) -> str:
    """Render a trade plan as a structured widget (markdown)."""

    side_emoji = "LONG" if plan.side.value == "buy" else "SHORT"
    _side_color = "green" if plan.side.value == "buy" else "red"  # noqa: F841

    # Entry lines
    entry_lines = []
    for i, entry in enumerate(plan.entries, 1):
        entry_lines.append(f"| Entry {i} | ${entry.price:,.2f} | {entry.size_pct}% of alloc |")
    entries_table = "\n".join(entry_lines)

    # Take-profit lines
    tp_lines = []
    for tp in plan.take_profits:
        tp_lines.append(f"| {tp.label} | ${tp.price:,.2f} | {tp.close_pct}% |")
    tp_table = "\n".join(tp_lines)

    # Cancel conditions
    cancel_list = "\n".join(f"- {c}" for c in plan.cancel_conditions)

    return f"""\
## Trade Plan: {plan.asset} — {side_emoji}

| Detail | Value |
|---|---|
| **Asset** | {plan.asset} |
| **Direction** | {side_emoji} |
| **Timeframe** | {plan.timeframe} |
| **Allocation** | {plan.allocation_pct}% of portfolio ({plan.allocation_risk_units}R) |
| **Risk/Reward** | {plan.expected_rr:.1f}x |

### Entry Orders

| Order | Price | Size |
|---|---|---|
{entries_table}

### Stop-Loss

| | Price |
|---|---|
| **Stop** | ${plan.stop_loss:,.2f} |

### Take-Profit Levels

| Level | Price | Close % |
|---|---|---|
{tp_table}

### Thesis

{plan.thesis}

### Invalidation

{plan.invalidation}

### Cancel Conditions

{cancel_list}

---
**Ready for execution** — confirm to send orders to the financial layer."""
