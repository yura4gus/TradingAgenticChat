"""HTML Widget: Compare — side-by-side asset comparison."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.actions import ActionGroup, navigate_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_pct,
    format_usd,
    section,
    tag,
)


@dataclass
class CompareAsset:
    """One side of the comparison."""

    symbol: str = ""
    price: float = 0
    change_24h_pct: float = 0
    trend: str = "neutral"
    smart_money_flow: str = ""
    risk_score: int = 50  # 0-100, lower = safer
    verdict: str = ""


@dataclass
class CompareData:
    """Data for the compare widget (use case #16)."""

    asset_a: CompareAsset = field(default_factory=CompareAsset)
    asset_b: CompareAsset = field(default_factory=CompareAsset)
    conclusion: str = ""
    better_for_style: dict[str, str] = field(default_factory=dict)  # style -> symbol


def render_compare_html(data: CompareData, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="⚖️",
        title="COMPARE",
        asset=f"{data.asset_a.symbol} vs {data.asset_b.symbol}",
    )

    def _render_side(a: CompareAsset) -> str:
        change_color = "buy" if a.change_24h_pct >= 0 else "sell"
        trend_variant = (
            "success"
            if a.trend in ("uptrend", "bullish")
            else ("danger" if a.trend in ("downtrend", "bearish") else "neutral")
        )
        risk_variant = (
            "success" if a.risk_score < 40 else ("danger" if a.risk_score > 70 else "warning")
        )
        return (
            f'<div style="flex:1;padding:var(--rx-spacing-md);'
            f"background:var(--rx-color-bg-section);"
            f'border-radius:var(--rx-radius-sm)">'
            f'<div style="text-align:center;margin-bottom:var(--rx-spacing-md)">'
            f'<div style="font-size:var(--rx-font-size-lg);font-weight:var(--rx-font-weight-bold)">'
            f"{a.symbol}</div>"
            f'<div style="font-family:var(--rx-font-mono);font-size:var(--rx-font-size-base)">'
            f"{format_usd(a.price)}</div>"
            f'<div style="color:var(--rx-color-{change_color});font-size:var(--rx-font-size-sm)">'
            f"{format_pct(a.change_24h_pct)}</div>"
            f"</div>"
            f'<div style="font-size:var(--rx-font-size-sm)">'
            f'<div style="display:flex;justify-content:space-between;'
            f'padding:var(--rx-spacing-xs) 0">'
            f'<span style="color:var(--rx-color-text-muted)">Trend</span>'
            f"{tag(a.trend, trend_variant)}</div>"
            f'<div style="display:flex;justify-content:space-between;'
            f'padding:var(--rx-spacing-xs) 0">'
            f'<span style="color:var(--rx-color-text-muted)">Smart Money</span>'
            f"<span>{_esc(a.smart_money_flow)}</span></div>"
            f'<div style="display:flex;justify-content:space-between;'
            f'padding:var(--rx-spacing-xs) 0">'
            f'<span style="color:var(--rx-color-text-muted)">Risk</span>'
            f"{tag(f'{a.risk_score}/100', risk_variant)}</div>"
            f"</div>"
            f"</div>"
        )

    body = (
        f'<div style="display:flex;gap:var(--rx-spacing-md)">'
        f"{_render_side(data.asset_a)}"
        f'<div style="display:flex;align-items:center;font-size:var(--rx-font-size-lg);'
        f'color:var(--rx-color-text-muted);font-weight:var(--rx-font-weight-bold)">VS</div>'
        f"{_render_side(data.asset_b)}"
        f"</div>"
    )

    # Style preferences
    if data.better_for_style:
        pref_html = ""
        for style, symbol in data.better_for_style.items():
            pref_html += (
                f'<div style="display:flex;justify-content:space-between;'
                f"padding:var(--rx-spacing-xs) 0;border-bottom:1px solid "
                f'var(--rx-color-border-subtle);font-size:var(--rx-font-size-sm)">'
                f'<span style="color:var(--rx-color-text-muted)">{_esc(style)}</span>'
                f'<span style="font-weight:var(--rx-font-weight-semibold)">{_esc(symbol)}</span>'
                f"</div>"
            )
        body += section("Better For", pref_html)

    # Conclusion
    if data.conclusion:
        body += (
            f'<div class="rx-alert rx-alert--info">'
            f"<span>💡</span>"
            f'<div style="font-size:var(--rx-font-size-sm)">{_esc(data.conclusion)}</div>'
            f"</div>"
        )

    actions = ActionGroup(
        actions=[
            navigate_action(f"Open {data.asset_a.symbol}", data.asset_a.symbol, icon="📈"),
            navigate_action(f"Open {data.asset_b.symbol}", data.asset_b.symbol, icon="📈"),
        ]
    )

    widget = WidgetCard(
        widget_type="COMPARE",
        header=header,
        body_html=body,
        actions=actions,
    )
    return widget.to_html(include_styles=include_styles)
