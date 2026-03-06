"""HTML Widget: Context Snapshot — unified data summary the agent uses."""

from __future__ import annotations

from context.snapshot import ContextSnapshot
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    kv_grid,
    section,
    stat_row,
    tag,
)


def render_snapshot_html(snapshot: ContextSnapshot, include_styles: bool = True) -> str:
    """Render a context snapshot as a rich HTML widget card."""
    header = CardHeader(
        icon="📸",
        title="CONTEXT SNAPSHOT",
        asset=snapshot.asset,
        badge=snapshot.snapshot_id[:8],
        badge_variant="info",
        subtitle=snapshot.timestamp[:19].replace("T", " "),
    )

    body = ""

    # --- Technical Analysis ---
    ta = snapshot.technical
    ta_items: list[tuple[str, str]] = []

    indicators = ta.get("indicators", {})
    for name, val in indicators.items():
        ta_items.append((name, str(val)))

    if ta_items:
        body += section("Technical Analysis", kv_grid(ta_items, columns=3))

    # Support / resistance levels
    levels_html = ""
    for price in ta.get("support_levels", []):
        levels_html += (
            f'<div class="rx-level rx-level--support">'
            f'<span class="rx-level__price">{format_usd(price)}</span>'
            f'<span class="rx-level__label">Support</span>'
            f"</div>"
        )
    for price in ta.get("resistance_levels", []):
        levels_html += (
            f'<div class="rx-level rx-level--resistance">'
            f'<span class="rx-level__price">{format_usd(price)}</span>'
            f'<span class="rx-level__label">Resistance</span>'
            f"</div>"
        )
    if levels_html:
        body += section("Key Levels", levels_html)

    # --- On-Chain Metrics ---
    onchain = snapshot.onchain
    if onchain:
        onchain_rows = ""
        for key, val in onchain.items():
            label = key.replace("_", " ").title()
            onchain_rows += stat_row(label, str(val))
        body += section("On-Chain Metrics", onchain_rows)

    # --- News & Social ---
    if snapshot.news:
        news_html = ""
        for item in snapshot.news[:5]:
            title = _esc(item.get("title", "—"))
            sentiment = item.get("sentiment", "neutral")
            variant = {"positive": "success", "negative": "danger"}.get(
                sentiment, "neutral"
            )
            news_html += (
                f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-sm);'
                f'padding:var(--rx-spacing-xs) 0;border-bottom:1px solid '
                f'var(--rx-color-border-subtle)">'
                f'<span style="flex:1;font-size:var(--rx-font-size-sm)">{title}</span>'
                f"{tag(sentiment, variant)}"
                f"</div>"
            )
        body += section("News & Social", news_html)

    # --- Risk Flags ---
    if snapshot.risk_flags:
        flags_html = ""
        for flag in snapshot.risk_flags:
            flags_html += (
                f'<div class="rx-alert rx-alert--warning">'
                f"⚠ {_esc(flag)}"
                f"</div>"
            )
        body += section("Risk Flags", flags_html)

    # --- Portfolio & Risk ---
    portfolio = snapshot.portfolio
    if portfolio:
        port_items = [
            (key.replace("_", " ").title(), str(val))
            for key, val in portfolio.items()
        ]
        body += section("Portfolio & Risk", kv_grid(port_items, columns=2))

    meta = CardMeta(updated_ago="just now")

    widget = WidgetCard(
        widget_type="SNAPSHOT",
        header=header,
        body_html=body,
        meta=meta,
        asset=snapshot.asset,
    )
    return widget.to_html(include_styles=include_styles)
