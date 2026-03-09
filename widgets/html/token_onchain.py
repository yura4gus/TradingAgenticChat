"""HTML Widget: Token On-chain Deep Dive — creator, pressure, risk flags."""

from __future__ import annotations

from models.widgets import TokenOnchainCard
from widgets.html.actions import ActionGroup, callback_action, navigate_action
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    gauge_bar,
    section,
    split_bar,
    stat_row,
)

FLAG_ICONS = {"check": "✅", "warning": "⚠️", "x": "❌"}


def render_token_onchain_html(card: TokenOnchainCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="🔬",
        title="TOKEN DEEP DIVE",
        asset=f"${card.asset}",
        badge="24h scan",
        badge_variant="info",
    )

    # Creator info
    c = card.creator
    creator_html = ""
    creator_html += stat_row("Creator", c.address_short)
    if c.twitter:
        creator_html += stat_row("Twitter", f"{c.twitter} ({c.twitter_followers // 1000}K)")
    creator_html += stat_row("Team wallets", f"{c.team_wallets} identified")
    holdings_variant = "warning" if c.team_holdings_pct > 5 else ""
    creator_html += stat_row("Team holdings", f"{c.team_holdings_pct}%", variant=holdings_variant)
    sell_variant = "success" if c.last_team_sell_days > 7 else "danger"
    creator_html += stat_row(
        "Last team sell", f"{c.last_team_sell_days} days ago", variant=sell_variant
    )
    body = section("Creator & Team", creator_html)

    # Buy/Sell pressure
    pressure_html = ""
    for p in card.buy_sell_pressure:
        pressure_html += (
            f'<div style="margin:var(--rx-spacing-xs) 0">'
            f'<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted);'
            f'min-width:30px;display:inline-block">{p.period}</span>'
            f"{split_bar(p.buy_pct, p.sell_pct, f'{p.buy_pct:.0f}%', f'{p.sell_pct:.0f}%')}"
            f"</div>"
        )
    body += section("Buy/Sell Pressure", pressure_html)

    # Risk flags
    flags_html = ""
    for flag in card.risk_flags:
        icon_key = flag.get("icon", "")
        icon_str = FLAG_ICONS.get(icon_key, "")
        text = flag.get("text", "")
        variant = "success" if icon_key == "check" else ("danger" if icon_key == "x" else "warning")
        flags_html += (
            f'<div class="rx-alert rx-alert--{variant}">'
            f"<span>{icon_str}</span>"
            f"<span>{_esc(text)}</span>"
            f"</div>"
        )
    body += section("Risk Flags", flags_html)

    # Safety score
    score_variant = (
        "success"
        if card.safety_score >= 70
        else ("warning" if card.safety_score >= 40 else "danger")
    )
    body += section(
        "Safety Score",
        gauge_bar(
            card.safety_score,
            100,
            variant=score_variant,
            label=f"{card.safety_score}/100",
        ),
    )

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)
    actions = ActionGroup(
        actions=[
            callback_action("Trade", f"trade plan {card.asset}", icon="📈"),
            navigate_action("Show on Chart", card.asset, view="chart"),
        ]
    )

    widget = WidgetCard(
        widget_type="TOKEN_ONCHAIN",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
