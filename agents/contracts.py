"""Core contracts for agent pipeline orchestration.

Phase 2 additions:
  - ``AnalysisContext`` — merged data bag for multi-agent workflows
  - ``StageTrace``      — per-stage timing / status for observability
  - ``PipelineTrace``   — full pipeline timing record
  - ``RetryPolicy``     — configurable retry settings per agent
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Agent result / widget job (Phase 1 — unchanged)
# ---------------------------------------------------------------------------


@dataclass
class AgentResult:
    """Normalized output from one agent stage."""

    agent: str
    status: Literal["ok", "partial", "failed"]
    confidence: float
    data: dict[str, Any]
    latency_ms: int
    fallback_used: bool = False
    error: str | None = None


@dataclass
class WidgetJob:
    """Widget assembly instruction."""

    widget_type: str
    prompt_id: str
    owner_agent: str
    stage_label: str
    required_inputs: list[str] = field(default_factory=list)
    optional: bool = False


# ---------------------------------------------------------------------------
# Pipeline plan / run (enhanced in Phase 2)
# ---------------------------------------------------------------------------


@dataclass
class RetryPolicy:
    """Retry settings for agent execution."""

    max_retries: int = 1
    backoff_seconds: float = 0.5
    fallback_to_demo: bool = True


@dataclass
class PipelinePlan:
    """Execution plan for one scenario."""

    scenario: str
    route: str
    parallel_agents: list[str]
    sequential_agents: list[str]
    widget_jobs: list[WidgetJob]
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)


@dataclass
class StageTrace:
    """Trace record for a single pipeline stage."""

    stage: str
    status: Literal["ok", "partial", "failed", "skipped"]
    latency_ms: int
    agent: str | None = None
    fallback_used: bool = False
    error: str | None = None


@dataclass
class PipelineTrace:
    """Full pipeline trace for observability."""

    run_id: str
    scenario: str
    stages: list[StageTrace] = field(default_factory=list)
    total_ms: int = 0

    def add(self, trace: StageTrace) -> None:
        self.stages.append(trace)


@dataclass
class AnalysisContext:
    """Merged data bag accumulated across agents.

    Each agent writes its results into ``sections[agent_name]``.
    Downstream agents can read from prior sections.
    """

    asset: str
    user_id: str = ""
    price_context: str = ""
    sections: dict[str, dict[str, Any]] = field(default_factory=dict)

    def merge(self, agent: str, data: dict[str, Any]) -> None:
        self.sections[agent] = data


@dataclass
class PipelineRun:
    """Resolved orchestration output ready for widget assembly."""

    run_id: str
    scenario: str
    route: str
    agent_results: dict[str, AgentResult]
    widget_payloads: dict[str, Any]
    stage_metrics_ms: dict[str, int] = field(default_factory=dict)
    trace: PipelineTrace | None = None
