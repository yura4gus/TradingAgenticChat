"""HTML Widget: Narrative Pulse — sector catalysts and movement patterns."""

from __future__ import annotations

from models.widgets import NarrativePulseCard
from widgets.html.actions import ActionGroup, callback_action
from widgets.html.base import (
    CardHeader,
    CardMeta,
    WidgetCard,
    _esc,
    format_pct,
    section,
    tag,
)


def render_narrative_pulse_html(card: NarrativePulseCard, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="📡",
        title="NARRATIVE PULSE",
        asset=card.narrative,
        badge="Week",
        badge_variant="info",
    )

    # Catalyst
    body = (
        f'<div class="rx-alert rx-alert--info">'
        f"<span>🔥</span>"
        f"<div>"
        f'<div style="font-weight:var(--rx-font-weight-semibold)">'
        f"This Week's Catalyst</div>"
        f"<div>\u201c{_esc(card.catalyst)}\u201d</div>"
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted);'
        f'margin-top:var(--rx-spacing-xs)">'
        f"{_esc(card.catalyst_source)} \u00b7 {card.catalyst_mentions} mentions</div>"
        f"</div>"
        f"</div>"
    )

    # Sector movers
    movers_html = ""
    for mover in card.sector_movers:
        variant = "success" if mover.change_pct > 0 else "danger"
        label_variant = (
            "info"
            if mover.label == "Leader"
            else ("warning" if mover.label == "Lagging" else "neutral")
        )
        movers_html += (
            f'<div style="display:flex;align-items:center;justify-content:space-between;'
            f"padding:var(--rx-spacing-xs) 0;"
            f'border-bottom:1px solid var(--rx-color-border-subtle)">'
            f'<span style="font-weight:var(--rx-font-weight-semibold)">{_esc(mover.symbol)}</span>'
            f'<span style="color:var(--rx-color-{variant});font-family:var(--rx-font-mono)">'
            f"{format_pct(mover.change_pct)}</span>"
            f"{tag(mover.label, label_variant)}"
            f"</div>"
        )
    body += section("Sector Movement (7D)", movers_html)

    # Pattern
    if card.pattern:
        body += (
            f'<div class="rx-alert rx-alert--warning">'
            f"<span>💡</span>"
            f"<div>"
            f'<div style="font-weight:var(--rx-font-weight-semibold)">Pattern Detected</div>'
            f'<div style="font-size:var(--rx-font-size-sm)">{_esc(card.pattern)}</div>'
            f"</div>"
            f"</div>"
        )

    # Insight
    if card.insight:
        body += (
            f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-secondary);'
            f'padding:var(--rx-spacing-sm) 0">{_esc(card.insight)}</div>'
        )

    meta = CardMeta(confidence=card.meta.confidence, updated_ago=card.meta.updated_ago)
    actions = ActionGroup(actions=[])
    if card.suggested_play:
        actions.actions.append(
            callback_action(
                f"View Setup: {card.suggested_play}", f"setup {card.suggested_play}", icon="📈"
            )
        )

    widget = WidgetCard(
        widget_type="NARRATIVE_PULSE",
        header=header,
        body_html=body,
        meta=meta,
        actions=actions,
        asset=card.narrative,
        data_source=card.meta.data_source,
    )
    return widget.to_html(include_styles=include_styles)
