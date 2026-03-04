"""HTML Widget: Idea Card — AI-suggested trade setup (screening)."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.actions import ActionGroup, callback_action, navigate_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    format_usd,
    tag,
)


@dataclass
class IdeaData:
    """Data for a single trade idea card (use case #14)."""

    asset: str = ""
    side: str = "buy"
    timeframe: str = "4h"
    entry_price: float = 0
    stop_loss: float = 0
    take_profit: float = 0
    confidence: int = 0
    thesis: str = ""
    risk_reward: float = 0
    tags: list[str] = field(default_factory=list)  # ["breakout", "whale_signal"]


def render_idea_card_html(data: IdeaData, include_styles: bool = True) -> str:
    side_variant = "buy" if data.side == "buy" else "sell"

    header = CardHeader(
        icon="💡",
        title="IDEA",
        asset=data.asset,
        badge=f"{data.side.upper()} | {data.timeframe}",
        badge_variant=side_variant,
        subtitle=f"Conf: {data.confidence}%",
    )

    # Entry / SL / TP
    sl_pct = (
        abs(data.stop_loss - data.entry_price) / data.entry_price * 100 if data.entry_price else 0
    )
    tp_pct = (
        abs(data.take_profit - data.entry_price) / data.entry_price * 100 if data.entry_price else 0
    )

    body = (
        f'<div style="display:flex;justify-content:space-between;'
        f'margin-bottom:var(--rx-spacing-md)">'
        # Entry
        f'<div style="text-align:center;flex:1">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Entry</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold)">'
        f"{format_usd(data.entry_price, compact=False)}</div>"
        f"</div>"
        # Stop
        f'<div style="text-align:center;flex:1">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-danger)">Stop</div>'
        f'<div style="font-family:var(--rx-font-mono);color:var(--rx-color-danger)">'
        f"{format_usd(data.stop_loss, compact=False)}</div>"
        f'<div style="font-size:var(--rx-font-size-xs)">(-{sl_pct:.1f}%)</div>'
        f"</div>"
        # Target
        f'<div style="text-align:center;flex:1">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-success)">Target</div>'
        f'<div style="font-family:var(--rx-font-mono);color:var(--rx-color-success)">'
        f"{format_usd(data.take_profit, compact=False)}</div>"
        f'<div style="font-size:var(--rx-font-size-xs)">(+{tp_pct:.1f}%)</div>'
        f"</div>"
        f"</div>"
    )

    # R:R badge
    body += (
        f'<div style="text-align:center;margin-bottom:var(--rx-spacing-md)">'
        f"{tag(f'R:R {data.risk_reward:.1f}x', 'success' if data.risk_reward >= 2 else 'warning')}"
        f"</div>"
    )

    # Thesis
    if data.thesis:
        body += (
            f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary);'
            f"padding:var(--rx-spacing-sm);background:var(--rx-color-bg-section);"
            f'border-radius:var(--rx-radius-sm)">'
            f"\U0001f4a1 {_esc(data.thesis)}"
            f"</div>"
        )

    # Tags
    if data.tags:
        tags_html = " ".join(tag(t, "info") for t in data.tags)
        body += (
            f'<div style="margin-top:var(--rx-spacing-sm);display:flex;'
            f'gap:var(--rx-spacing-xs);flex-wrap:wrap">{tags_html}</div>'
        )

    actions = ActionGroup(
        actions=[
            navigate_action(f"Open {data.asset} Chat", data.asset, icon="💬"),
            callback_action("View Full Setup", f"setup {data.asset}", icon="📈"),
        ]
    )

    widget = WidgetCard(
        widget_type="IDEA_CARD",
        header=header,
        body_html=body,
        actions=actions,
        asset=data.asset,
        extra_classes=["rx-widget--compact"],
    )
    return widget.to_html(include_styles=include_styles)
