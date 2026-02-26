"""Widget: Whale Tracker.

Supply distribution by wallet size + whale movements.
"""

from __future__ import annotations

from models.widgets import WhaleTrackerCard


def render_whale_tracker(card: WhaleTrackerCard) -> str:
    """Render a whale tracker widget."""

    # Supply distribution bars
    dist_rows = []
    for tier in card.supply_distribution:
        bar_len = int(tier.pct / 5)
        bar = "=" * bar_len + "-" * (20 - bar_len)
        dist_rows.append(
            f"| {tier.emoji} {tier.label} ({tier.range_label}) | [{bar}] {tier.pct}% |"
        )
    dist_table = "\n".join(dist_rows) if dist_rows else "| — | No data |"

    # Net flow
    net = card.inflow_24h - abs(card.outflow_24h)
    net_sign = "+" if net >= 0 else ""
    flow_line = (
        f"| Inflow | +${card.inflow_24h / 1e6:.1f}M |\n"
        f"| Outflow | -${abs(card.outflow_24h) / 1e6:.1f}M |\n"
        f"| **Net** | **{net_sign}${net / 1e6:.1f}M** |"
    )

    # Notable transactions
    tx_lines = []
    for tx in card.notable_txs[:5]:
        tx_lines.append(
            f"- {tx.address_short} -> {tx.destination} "
            f"${tx.amount_usd / 1e6:.1f}M {tx.signal_icon} {tx.signal}"
        )
    txs = "\n".join(tx_lines) if tx_lines else "- No notable transactions"

    conf = f"Conf: {card.meta.confidence}" if card.meta.confidence else ""

    return f"""\
## WHALE TRACKER — {card.asset}

### Supply Distribution

| Tier | Distribution |
|---|---|
{dist_table}

### Last 24h Flow

| | Amount |
|---|---|
{flow_line}

### Notable Transactions

{txs}

{conf}"""
