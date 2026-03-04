"""HTML Widget: Decision Trace — audit log of agent reasoning."""

from __future__ import annotations

from dataclasses import dataclass, field

from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    section,
    tag,
)


@dataclass
class TraceSignal:
    """A single signal that contributed to the decision."""

    source: str = ""  # "technical", "onchain", "sentiment", "news"
    indicator: str = ""
    value: str = ""
    weight: str = ""  # "high", "medium", "low"
    direction: str = ""  # "bullish", "bearish", "neutral"


@dataclass
class DecisionTraceData:
    """Data for the decision trace widget (use case #19)."""

    asset: str = ""
    decision: str = ""  # "BUY", "SELL", "HOLD", "AVOID"
    confidence: int = 0
    signals: list[TraceSignal] = field(default_factory=list)
    critical_factors: list[str] = field(default_factory=list)
    risk_flags: list[str] = field(default_factory=list)
    plan_id: str = ""


def render_decision_trace_html(data: DecisionTraceData, include_styles: bool = True) -> str:
    header = CardHeader(
        icon="🔍",
        title="DECISION TRACE",
        asset=data.asset,
        badge=f"Conf: {data.confidence}%",
        badge_variant="info",
    )

    # Decision summary
    decision_color = {
        "BUY": "var(--rx-color-buy)",
        "SELL": "var(--rx-color-sell)",
        "HOLD": "var(--rx-color-warning)",
        "AVOID": "var(--rx-color-danger)",
    }.get(data.decision.upper(), "var(--rx-color-text)")

    body = (
        f'<div style="text-align:center;padding:var(--rx-spacing-md);'
        f"background:var(--rx-color-bg-section);border-radius:var(--rx-radius-sm);"
        f'margin-bottom:var(--rx-spacing-md)">'
        f'<div style="font-size:var(--rx-font-size-xs);color:var(--rx-color-text-muted);'
        f'text-transform:uppercase">Agent Decision</div>'
        f'<div style="font-size:var(--rx-font-size-xl);font-weight:var(--rx-font-weight-bold);'
        f'color:{decision_color}">{data.decision.upper()}</div>'
        f"</div>"
    )

    # Signals table
    if data.signals:
        table = (
            '<table class="rx-table">'
            "<thead><tr><th>Source</th><th>Indicator</th><th>Value</th>"
            "<th>Weight</th><th>Direction</th></tr></thead>"
            "<tbody>"
        )
        for s in data.signals:
            dir_variant = (
                "success"
                if s.direction == "bullish"
                else ("danger" if s.direction == "bearish" else "neutral")
            )
            weight_variant = "info" if s.weight == "high" else "neutral"
            table += (
                f"<tr>"
                f"<td>{tag(s.source, 'neutral')}</td>"
                f"<td>{_esc(s.indicator)}</td>"
                f'<td style="font-family:var(--rx-font-mono)">{_esc(s.value)}</td>'
                f"<td>{tag(s.weight, weight_variant)}</td>"
                f"<td>{tag(s.direction, dir_variant)}</td>"
                f"</tr>"
            )
        table += "</tbody></table>"
        body += section("Signals Used", table)

    # Critical factors
    if data.critical_factors:
        factors_html = ""
        for f in data.critical_factors:
            factors_html += (
                f'<div style="font-size:var(--rx-font-size-sm);padding:var(--rx-spacing-xs) 0;'
                f'border-bottom:1px solid var(--rx-color-border-subtle)">'
                f'<span style="color:var(--rx-color-primary);margin-right:var(--rx-spacing-sm)">'
                f"\u2b50</span>{_esc(f)}</div>"
            )
        body += section("Critical Factors", factors_html)

    # Risk flags
    if data.risk_flags:
        flags_html = ""
        for rf in data.risk_flags:
            flags_html += (
                f'<div class="rx-alert rx-alert--warning"><span>\u26a0\ufe0f</span>{_esc(rf)}</div>'
            )
        body += section("Risk Flags", flags_html)

    widget = WidgetCard(
        widget_type="DECISION_TRACE",
        header=header,
        body_html=body,
        asset=data.asset,
        extra_data={"plan-id": data.plan_id},
    )
    return widget.to_html(include_styles=include_styles)
