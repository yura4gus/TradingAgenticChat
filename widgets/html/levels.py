"""HTML Widget: Levels — key support/resistance price levels."""

from __future__ import annotations

from models.widgets import LevelsCard
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_usd,
    tag,
)


def render_levels_html(card: LevelsCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="📏",
        title="LEVELS",
        asset=card.asset,
        badge=format_usd(card.current_price),
        badge_variant="info",
    )

    # Summary stats
    body = (
        f'<div style="display:flex;justify-content:space-between;'
        f"padding:var(--rx-spacing-sm);background:var(--rx-color-bg-section);"
        f'border-radius:var(--rx-radius-sm);margin-bottom:var(--rx-spacing-md)">'
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Nearest Support</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold);'
        f'color:var(--rx-color-buy)">{format_usd(card.nearest_support)}</div>'
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Range</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold)">'
        f"{card.range_pct:.1f}%</div>"
        f"</div>"
        f'<div style="text-align:center">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
        f"Nearest Resistance</div>"
        f'<div style="font-family:var(--rx-font-mono);font-weight:var(--rx-font-weight-semibold);'
        f'color:var(--rx-color-sell)">{format_usd(card.nearest_resistance)}</div>'
        f"</div>"
        f"</div>"
    )

    # Price levels ladder
    levels_html = ""
    for level in card.levels:
        strength_tag = tag(
            level.strength,
            (
                "success"
                if level.strength == "strong"
                else "warning"
                if level.strength == "medium"
                else "neutral"
            ),
        )
        source_tag = tag(level.source, "neutral") if level.source else ""
        touches_str = (
            (
                f'<span style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted)">'
                f"{level.touches}x</span>"
            )
            if level.touches
            else ""
        )

        levels_html += (
            f'<div class="rx-level rx-level--{level.level_type}">'
            f'<span class="rx-level__price">{format_usd(level.price)}</span>'
            f'<span class="rx-level__label">{_esc(level.label)}</span>'
            f"{strength_tag} {source_tag} {touches_str}"
            f"</div>"
        )
    body += levels_html

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)

    widget = WidgetCard(
        widget_type="LEVELS",
        header=header,
        body_html=body,
        meta=meta,
        asset=card.asset,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
