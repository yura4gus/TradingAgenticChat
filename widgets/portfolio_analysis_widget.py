"""Widget: Portfolio Analysis.

Wallet analysis with allocation, risk assessment, and rebalance suggestions.
"""

from __future__ import annotations

from models.widgets import PortfolioAnalysisCard


def render_portfolio_analysis(card: PortfolioAnalysisCard) -> str:
    """Render a portfolio analysis widget."""

    sign = "+" if card.mtd_change_pct >= 0 else ""

    # Holdings table
    holding_rows = []
    for h in card.holdings:
        bar_len = max(1, int(h.allocation_pct / 3))
        bar = "=" * bar_len + "-" * (33 - bar_len)
        holding_rows.append(
            f"| {h.symbol} | {h.allocation_pct}% | [{bar}] |"
        )
    holdings_table = "\n".join(holding_rows) if holding_rows else "| — | — | — |"

    # Risk notes
    risk_items = "\n".join(f"- {r}" for r in card.risk_notes) if card.risk_notes else "- No issues"

    # Rebalance suggestions
    rebalance_rows = []
    for s in card.rebalance_suggestions:
        rebalance_rows.append(f"| {s.action} | {s.reason} |")
    rebalance_table = "\n".join(rebalance_rows) if rebalance_rows else "| — | No suggestions |"

    return f"""\
## PORTFOLIO ANALYSIS

**Total Value:** ${card.total_value_usd:,.0f} ({sign}{card.mtd_change_pct}% MTD)

### Allocation

| Asset | % | Distribution |
|---|---|---|
{holdings_table}

### Risk Assessment

{risk_items}

### Suggested Rebalance

| Action | Reason |
|---|---|
{rebalance_table}"""
