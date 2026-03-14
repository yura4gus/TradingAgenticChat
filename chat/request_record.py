"""Unified request record — persisted process trail per completed request.

Aggregates: process steps, sources used, widgets built, agents involved,
cost breakdown, and timing into a single inspectable record.

Phase 1 of Process UX V2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Source record
# ---------------------------------------------------------------------------


@dataclass
class SourceRecord:
    """A single data provider call within a request."""

    provider: str  # "mcp_technical" / "mcp_onchain" / "llm_claude" / etc.
    source_type: str  # "live" / "demo" / "cached" / "fallback"
    freshness: str = "unknown"  # "real-time" / "5m delay" / "cached 2h ago"
    calls_count: int = 1
    tokens_used: int = 0
    latency_ms: int = 0
    url: str | None = None  # #5: optional source URL for clickable links

    def to_dict(self) -> dict[str, Any]:
        d = {
            "provider": self.provider,
            "sourceType": self.source_type,
            "freshness": self.freshness,
            "callsCount": self.calls_count,
            "tokensUsed": self.tokens_used,
            "latencyMs": self.latency_ms,
        }
        if self.url:
            d["url"] = self.url
        return d


# ---------------------------------------------------------------------------
# Cost breakdown
# ---------------------------------------------------------------------------


@dataclass
class CostBreakdown:
    """Detailed cost breakdown for a request."""

    total_credits: int = 0
    base_cost: int = 0
    llm_cost: int = 0
    data_cost: int = 0
    agent_cost: int = 0
    steps_count: int = 0
    agents_count: int = 0
    providers_count: int = 0
    total_tokens: int = 0

    @property
    def summary(self) -> str:
        parts: list[str] = []
        if self.agents_count:
            parts.append(f"{self.agents_count} agent{'s' if self.agents_count > 1 else ''}")
        if self.providers_count:
            parts.append(f"{self.providers_count} source{'s' if self.providers_count > 1 else ''}")
        if self.steps_count:
            parts.append(f"{self.steps_count} step{'s' if self.steps_count > 1 else ''}")
        if self.total_tokens:
            parts.append(f"{self.total_tokens} tokens")
        return " + ".join(parts) if parts else "minimal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "totalCredits": self.total_credits,
            "baseCost": self.base_cost,
            "llmCost": self.llm_cost,
            "dataCost": self.data_cost,
            "agentCost": self.agent_cost,
            "stepsCount": self.steps_count,
            "agentsCount": self.agents_count,
            "providersCount": self.providers_count,
            "totalTokens": self.total_tokens,
            "summary": self.summary,
        }


# ---------------------------------------------------------------------------
# Step record (serializable snapshot of a completed ProcessStep)
# ---------------------------------------------------------------------------


@dataclass
class StepRecord:
    """Lightweight snapshot of a completed process step."""

    id: str
    label: str
    status: str  # "completed" / "skipped"
    agent_name: str | None = None
    widget_type: str | None = None
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "label": self.label,
            "status": self.status,
        }
        if self.agent_name:
            d["agentName"] = self.agent_name
        if self.widget_type:
            d["widgetType"] = self.widget_type
        if self.duration_ms:
            d["durationMs"] = self.duration_ms
        return d


# ---------------------------------------------------------------------------
# Request Record
# ---------------------------------------------------------------------------


@dataclass
class RequestRecord:
    """Unified record of a completed request — persisted in chat history."""

    request_id: str
    request_kind: str
    asset_symbol: str
    task_header: str

    # Process trail
    steps: list[StepRecord] = field(default_factory=list)
    agents_used: list[str] = field(default_factory=list)
    status: str = "done"  # done / failed / stopped

    # Sources
    sources: list[SourceRecord] = field(default_factory=list)
    data_mode: str = "unknown"  # "live" / "demo" / "mixed"

    # Widgets
    widgets_built: list[str] = field(default_factory=list)
    widget_completeness: dict[str, float] = field(default_factory=dict)

    # Cost
    credits_charged: int = 0
    cost_breakdown: CostBreakdown = field(default_factory=CostBreakdown)

    # Timing
    started_at: str = field(default_factory=_now_iso)
    completed_at: str = field(default_factory=_now_iso)
    duration_ms: int = 0
    stage_durations_ms: dict[str, int] = field(default_factory=dict)

    # Result
    completion_summary: str = ""
    final_outcome: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to event payload for frontend."""
        return {
            "event": "request_record",
            "requestId": self.request_id,
            "requestKind": self.request_kind,
            "assetSymbol": self.asset_symbol,
            "taskHeader": self.task_header,
            "steps": [s.to_dict() for s in self.steps],
            "agentsUsed": self.agents_used,
            "status": self.status,
            "sources": [s.to_dict() for s in self.sources],
            "dataMode": self.data_mode,
            "widgetsBuilt": self.widgets_built,
            "widgetCompleteness": self.widget_completeness,
            "creditsCharged": self.credits_charged,
            "costBreakdown": self.cost_breakdown.to_dict(),
            "startedAt": self.started_at,
            "completedAt": self.completed_at,
            "durationMs": self.duration_ms,
            "stageDurationsMs": self.stage_durations_ms,
            "completionSummary": self.completion_summary,
            "finalOutcome": self.final_outcome,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RequestRecord:
        """Deserialize from stored dict."""
        steps = [
            StepRecord(
                id=s.get("id", ""),
                label=s.get("label", ""),
                status=s.get("status", "completed"),
                agent_name=s.get("agentName"),
                widget_type=s.get("widgetType"),
                duration_ms=s.get("durationMs", 0),
            )
            for s in data.get("steps", [])
        ]
        sources = [
            SourceRecord(
                provider=s.get("provider", ""),
                source_type=s.get("sourceType", "unknown"),
                freshness=s.get("freshness", "unknown"),
                calls_count=s.get("callsCount", 1),
                tokens_used=s.get("tokensUsed", 0),
                latency_ms=s.get("latencyMs", 0),
                url=s.get("url"),
            )
            for s in data.get("sources", [])
        ]
        cb = data.get("costBreakdown", {})
        cost_breakdown = CostBreakdown(
            total_credits=cb.get("totalCredits", 0),
            base_cost=cb.get("baseCost", 0),
            llm_cost=cb.get("llmCost", 0),
            data_cost=cb.get("dataCost", 0),
            agent_cost=cb.get("agentCost", 0),
            steps_count=cb.get("stepsCount", 0),
            agents_count=cb.get("agentsCount", 0),
            providers_count=cb.get("providersCount", 0),
            total_tokens=cb.get("totalTokens", 0),
        )
        return cls(
            request_id=data.get("requestId", ""),
            request_kind=data.get("requestKind", ""),
            asset_symbol=data.get("assetSymbol", ""),
            task_header=data.get("taskHeader", ""),
            steps=steps,
            agents_used=data.get("agentsUsed", []),
            status=data.get("status", "done"),
            sources=sources,
            data_mode=data.get("dataMode", "unknown"),
            widgets_built=data.get("widgetsBuilt", []),
            widget_completeness=data.get("widgetCompleteness", {}),
            credits_charged=data.get("creditsCharged", 0),
            cost_breakdown=cost_breakdown,
            started_at=data.get("startedAt", ""),
            completed_at=data.get("completedAt", ""),
            duration_ms=data.get("durationMs", 0),
            stage_durations_ms=data.get("stageDurationsMs", {}),
            completion_summary=data.get("completionSummary", ""),
            final_outcome=data.get("finalOutcome", ""),
        )
