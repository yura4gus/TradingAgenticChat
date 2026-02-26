"""HTML Widget: Risk Warning — automatic risk alerts."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.base import (
    CardHeader, WidgetCard, section, tag,
)
from widgets.html.actions import ActionGroup, callback_action, ActionVariant


@dataclass
class RiskWarningData:
    """Data for the risk warning widget (use case #12)."""

    severity: str = "warning"  # "warning" | "critical"
    title: str = ""
    description: str = ""
    trigger: str = ""  # what caused this warning
    suggested_actions: list[str] = field(default_factory=list)
    asset: str = ""
    position_id: str = ""


def render_risk_warning_html(data: RiskWarningData, include_styles: bool = True) -> str:
    is_critical = data.severity == "critical"
    variant = "danger" if is_critical else "warning"
    icon = "&#x1F6A8;" if is_critical else "&#x26A0;&#xFE0F;"

    header = CardHeader(
        icon=icon,
        title="RISK WARNING",
        asset=data.asset,
        badge=data.severity.upper(),
        badge_variant="sell" if is_critical else "info",
    )

    body = (
        f'<div class="rx-alert rx-alert--{variant}">'
        f'<span style="font-size:var(--rx-font-size-lg)">{icon}</span>'
        f'<div>'
        f'<div style="font-weight:var(--rx-font-weight-bold)">{data.title}</div>'
        f'<div style="font-size:var(--rx-font-size-sm);margin-top:var(--rx-spacing-xs)">'
        f'{data.description}</div>'
        f'</div>'
        f'</div>'
    )

    if data.trigger:
        body += (
            f'<div style="font-size:var(--rx-font-size-sm);color:var(--rx-color-text-muted);'
            f'padding:var(--rx-spacing-sm) 0">'
            f'<strong>Trigger:</strong> {data.trigger}</div>'
        )

    # Suggested actions
    if data.suggested_actions:
        actions_html = ""
        for i, action_text in enumerate(data.suggested_actions, 1):
            actions_html += (
                f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-sm);'
                f'padding:var(--rx-spacing-sm);background:var(--rx-color-bg-section);'
                f'border-radius:var(--rx-radius-sm);margin:var(--rx-spacing-xs) 0">'
                f'<span style="font-weight:var(--rx-font-weight-bold);'
                f'color:var(--rx-color-primary)">{i}</span>'
                f'<span style="font-size:var(--rx-font-size-sm)">{action_text}</span>'
                f'</div>'
            )
        body += section("Suggested Actions", actions_html)

    actions = ActionGroup(actions=[
        callback_action("Reduce Exposure", f"reduce exposure {data.asset}",
                        variant=ActionVariant.DANGER, icon="&#x1F6E1;&#xFE0F;"),
        callback_action("Tighten Stop", f"tighten stop {data.position_id}",
                        icon="&#x1F512;"),
        callback_action("Dismiss", "dismiss warning"),
    ])

    widget = WidgetCard(
        widget_type="RISK_WARNING",
        header=header,
        body_html=body,
        actions=actions,
        asset=data.asset,
        extra_classes=["rx-widget--alert"],
    )
    return widget.to_html(include_styles=include_styles)
