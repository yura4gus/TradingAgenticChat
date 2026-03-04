"""Widget: Position status card.

Shows live position state, order statuses, PnL, risk warnings, and suggestions.
"""

from __future__ import annotations

from models.position import ExecutionStatus, Position

_STATUS_ICONS = {
    ExecutionStatus.ACCEPTED: "Accepted",
    ExecutionStatus.PLACED: "Placed",
    ExecutionStatus.PARTIALLY_FILLED: "Partial",
    ExecutionStatus.FILLED: "Filled",
    ExecutionStatus.CANCELLED: "Cancelled",
    ExecutionStatus.ERROR: "ERROR",
}


def render_position_status(position: Position) -> str:
    """Render a position status widget."""

    pnl_sign = "+" if position.unrealized_pnl >= 0 else ""
    pnl_pct_sign = "+" if position.unrealized_pnl_pct >= 0 else ""

    # Order status table
    order_rows = []
    for o in position.orders:
        status_label = _STATUS_ICONS.get(o.status, o.status.value)
        error_note = f" — {o.error_reason}" if o.error_reason else ""
        order_rows.append(
            f"| {o.order_type.upper()} | ${o.price:,.2f} | {status_label}{error_note} |"
        )
    orders_table = "\n".join(order_rows) if order_rows else "| — | — | No orders |"

    # Risk warnings
    warnings = ""
    if position.risk_warnings:
        warning_items = "\n".join(f"- {w}" for w in position.risk_warnings)
        warnings = f"\n### Risk Warnings\n\n{warning_items}\n"

    # Suggestions
    suggestions = ""
    if position.suggestions:
        suggestion_items = "\n".join(f"- {s}" for s in position.suggestions)
        suggestions = f"\n### Suggestions\n\n{suggestion_items}\n"

    pnl_cell = (
        f"{pnl_sign}${position.unrealized_pnl:,.2f}"
        f" ({pnl_pct_sign}{position.unrealized_pnl_pct:.2f}%)"
    )

    return f"""\
## Position: {position.asset} — {position.side.upper()}

| Detail | Value |
|---|---|
| **Status** | {position.status.value.replace("_", " ").title()} |
| **Entry Avg** | ${position.entry_avg:,.2f} |
| **Current Price** | ${position.current_price:,.2f} |
| **Size** | {position.size} |
| **Unrealized PnL** | {pnl_cell} |

### Orders

| Type | Price | Status |
|---|---|---|
{orders_table}
{warnings}{suggestions}"""
