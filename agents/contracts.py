"""Core contracts for agent pipeline orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    """Normalized output from one agent stage."""

    agent: str
    status: str
    confidence: float
    data: dict[str, Any]
    latency_ms: int


@dataclass
class WidgetJob:
    """Widget assembly instruction."""

    widget_type: str
    prompt_id: str
    owner_agent: str
    stage_label: str
    required_inputs: list[str] = field(default_factory=list)
    optional: bool = False


@dataclass
class PipelinePlan:
    """Execution plan for one scenario."""

    scenario: str
    route: str
    parallel_agents: list[str]
    sequential_agents: list[str]
    widget_jobs: list[WidgetJob]


@dataclass
class PipelineRun:
    """Resolved orchestration output ready for widget assembly."""

    run_id: str
    scenario: str
    route: str
    agent_results: dict[str, AgentResult]
    widget_payloads: dict[str, Any]
    stage_metrics_ms: dict[str, int] = field(default_factory=dict)
