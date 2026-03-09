"""HTML Widget: Portfolio Analysis — holdings, risk, rebalance suggestions."""

from __future__ import annotations

from models.widgets import PortfolioAnalysisCard
from widgets.html.actions import ActionGroup, ActionVariant, callback_action
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    gauge_bar,
    section,
)


def render_portfolio_analysis_html(card: PortfolioAnalysisCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="📊",
        title="PORTFOLIO ANALYSIS",
        subtitle="Your Wallet",
    )

    # Total value + MTD
    mtd_variant = "success" if card.mtd_change_pct >= 0 else "danger"
    mtd_sign = "+" if card.mtd_change_pct >= 0 else ""
    body = (
        f'<div style="text-align:center;margin-bottom:var(--rx-spacing-lg)">'
        f'<div style="font-size:var(--rx-font-size-2xl);font-weight:var(--rx-font-weight-bold);'
        f'font-family:var(--rx-font-mono)">{format_usd(card.total_value_usd)}</div>'
        f'<div style="color:var(--rx-color-{mtd_variant});font-size:var(--rx-font-size-sm)">'
        f"{mtd_sign}{card.mtd_change_pct:.1f}% MTD</div>"
        f"</div>"
    )

    # Holdings
    holdings_html = ""
    for h in card.holdings:
        variant = "primary" if h.allocation_pct > 30 else "success"
        holdings_html += gauge_bar(
            h.allocation_pct,
            100,
            variant=variant,
            label=f"{h.symbol} ({format_usd(h.value_usd)})",
        )
    body += section("Allocation", holdings_html)

    # Risk notes
    risk_html = ""
    for note in card.risk_notes:
        icon = "⚠️" if note.startswith(("Concentration", "Correlation")) else ("✅")
        variant = "warning" if icon == "⚠️" else "success"
        risk_html += (
            f'<div class="rx-alert rx-alert--{variant}"><span>{icon}</span>{_esc(note)}</div>'
        )
    body += section("Risk Notes", risk_html)

    # Rebalance suggestions
    if card.rebalance_suggestions:
        reb_html = ""
        for s in card.rebalance_suggestions:
            reb_html += (
                f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-sm);'
                f"padding:var(--rx-spacing-xs) 0;border-bottom:1px solid "
                f'var(--rx-color-border-subtle)">'
                f'<span style="color:var(--rx-color-primary)">↓</span>'
                f'<span style="font-weight:var(--rx-font-weight-medium)">{_esc(s.action)}</span>'
                f'<span style="color:var(--rx-color-text-muted);font-size:var(--rx-font-size-xs)">'
                f"\u2192 {_esc(s.reason)}</span>"
                f"</div>"
            )
        body += section("💡 Suggested Rebalance", reb_html)

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)
    actions = ActionGroup(
        actions=[
            callback_action("Custom Allocation", "customize allocation", icon="⚙️"),
            callback_action(
                "Execute Rebalance", "execute rebalance", variant=ActionVariant.PRIMARY, icon="🔄"
            ),
        ]
    )

    widget = WidgetCard(
        widget_type="PORTFOLIO_ANALYSIS",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
