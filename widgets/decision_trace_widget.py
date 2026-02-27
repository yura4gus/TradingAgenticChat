"""Widget: Decision Trace — agent reasoning audit log (markdown)."""

from __future__ import annotations

from widgets.html.decision_trace import DecisionTraceData


def render_decision_trace(data: DecisionTraceData) -> str:
    """Render a decision trace audit log as markdown."""
    lines = [
        f"## DECISION TRACE — {data.asset}\n",
        f"**Decision: {data.decision.upper()}** | Confidence: {data.confidence}%\n",
    ]

    if data.signals:
        lines.append("### Signals Used\n")
        lines.append("| Source | Indicator | Value | Weight | Direction |")
        lines.append("|---|---|---|---|---|")
        for s in data.signals:
            lines.append(
                f"| {s.source} | {s.indicator} | {s.value} | {s.weight} | {s.direction} |"
            )

    if data.critical_factors:
        lines.append("\n### Critical Factors\n")
        for f in data.critical_factors:
            lines.append(f"- {f}")

    if data.risk_flags:
        lines.append("\n### Risk Flags\n")
        for rf in data.risk_flags:
            lines.append(f"- {rf}")

    return "\n".join(lines)
