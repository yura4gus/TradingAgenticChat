"""Widget: Risk Warning — automatic risk alerts (markdown)."""

from __future__ import annotations

from widgets.html.risk_warning import RiskWarningData


def render_risk_warning(data: RiskWarningData) -> str:
    """Render a risk warning widget as markdown."""
    icon = "!!!" if data.severity == "critical" else "!!"

    lines = [
        f"## {icon} RISK WARNING — {data.asset} [{data.severity.upper()}]\n",
        f"**{data.title}**\n",
        data.description,
    ]

    if data.trigger:
        lines.append(f"\n**Trigger:** {data.trigger}")

    if data.suggested_actions:
        lines.append("\n### Suggested Actions\n")
        for i, action in enumerate(data.suggested_actions, 1):
            lines.append(f"{i}. {action}")

    return "\n".join(lines)
