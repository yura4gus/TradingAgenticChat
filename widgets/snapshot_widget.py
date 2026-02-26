"""Widget: Context snapshot summary card.

Renders the one-shot context snapshot that the agent uses for decision-making.
"""

from __future__ import annotations

from context.snapshot import ContextSnapshot


def render_snapshot(snapshot: ContextSnapshot) -> str:
    """Render a context snapshot as a summary widget."""

    # Technical analysis
    ta = snapshot.technical
    ta_levels = ""
    if ta.get("support_levels") or ta.get("resistance_levels"):
        supports = ", ".join(f"${s:,.2f}" for s in ta.get("support_levels", []))
        resistances = ", ".join(f"${r:,.2f}" for r in ta.get("resistance_levels", []))
        ta_levels = f"| Support | {supports} |\n| Resistance | {resistances} |"

    indicators_str = ""
    if ta.get("indicators"):
        indicator_rows = []
        for name, val in ta["indicators"].items():
            indicator_rows.append(f"| {name} | {val} |")
        indicators_str = "\n".join(indicator_rows)

    # Onchain
    onchain = snapshot.onchain
    onchain_rows = []
    for key, val in onchain.items():
        onchain_rows.append(f"| {key.replace('_', ' ').title()} | {val} |")
    onchain_str = "\n".join(onchain_rows) if onchain_rows else "| — | No data |"

    # News
    news_items = ""
    if snapshot.news:
        news_lines = []
        for item in snapshot.news[:5]:
            title = item.get("title", "—")
            sentiment = item.get("sentiment", "neutral")
            news_lines.append(f"- {title} [{sentiment}]")
        news_items = "\n".join(news_lines)
    else:
        news_items = "- No recent news"

    # Risk flags
    risk_flags = ""
    if snapshot.risk_flags:
        risk_flags = "\n".join(f"- {f}" for f in snapshot.risk_flags)
    else:
        risk_flags = "- No active risk flags"

    # Portfolio
    portfolio = snapshot.portfolio
    portfolio_rows = []
    for key, val in portfolio.items():
        portfolio_rows.append(f"| {key.replace('_', ' ').title()} | {val} |")
    portfolio_str = "\n".join(portfolio_rows) if portfolio_rows else "| — | No data |"

    return f"""\
## Context Snapshot: {snapshot.asset} [{snapshot.snapshot_id[:8]}]

### Technical Analysis

| Level | Prices |
|---|---|
{ta_levels}

| Indicator | Value |
|---|---|
{indicators_str}

### On-Chain Metrics

| Metric | Value |
|---|---|
{onchain_str}

### News & Social

{news_items}

### Risk Flags

{risk_flags}

### Portfolio & Risk

| Parameter | Value |
|---|---|
{portfolio_str}

---
*Snapshot taken at {snapshot.timestamp}*"""
