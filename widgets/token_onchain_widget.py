"""Widget: Token Onchain deep dive.

Full on-chain picture for new/small cap tokens: creator info,
buy/sell pressure, risk flags, safety score.
"""

from __future__ import annotations

from models.widgets import TokenOnchainCard


def render_token_onchain(card: TokenOnchainCard) -> str:
    """Render a token onchain widget."""

    # Creator info
    c = card.creator
    last_sell = (
        f"{c.last_team_sell_days} days ago"
        if c.last_team_sell_days > 0
        else "Never"
    )
    creator_section = (
        f"| Creator | {c.address_short} |\n"
        f"| Twitter | {c.twitter} ({c.twitter_followers:,} followers) |\n"
        f"| Team wallets | {c.team_wallets} identified |\n"
        f"| Team holdings | {c.team_holdings_pct}% supply |\n"
        f"| Last team sell | {last_sell} |"
    )

    # Buy/Sell pressure
    pressure_header = "| Period |" + " ".join(
        f" {p.period} |" for p in card.buy_sell_pressure
    )
    buy_row = "| Buy |" + " ".join(
        f" {p.buy_pct}% |" for p in card.buy_sell_pressure
    )
    sell_row = "| Sell |" + " ".join(
        f" {p.sell_pct}% |" for p in card.buy_sell_pressure
    )
    sep = "|---|" + "---|" * len(card.buy_sell_pressure)

    # Risk flags
    flags = []
    for flag in card.risk_flags:
        icon = flag.get("icon", "-")
        text = flag.get("text", "")
        flags.append(f"- {icon} {text}")
    flags_str = "\n".join(flags) if flags else "- No flags available"

    # Safety score color
    score_label = "HIGH" if card.safety_score >= 70 else "MEDIUM" if card.safety_score >= 40 else "LOW"

    return f"""\
## ONCHAIN DEEP DIVE — {card.asset}

### Creator & Team

| Detail | Value |
|---|---|
{creator_section}

### Buy/Sell Pressure

{pressure_header}
{sep}
{buy_row}
{sell_row}

### Risk Flags

{flags_str}

### Safety Score: {card.safety_score}/100 ({score_label})"""
