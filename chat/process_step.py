"""ProcessStep / ProcessFlow — runtime-driven process state models.

These models represent the actual runtime state of a request being processed.
Steps are only created when real work happens — no fake thinking, no fake progress.

Usage::

    from chat.process_step import ProcessStep, ProcessFlow

    flow = ProcessFlow.create("req-001", "dashboard", "BTC")
    flow = flow.begin_step("quick_stats")       # one active step
    flow = flow.complete_step("quick_stats", widget_type="QUICK_STATS")
    flow = flow.begin_step("market_mood")        # next active step
    flow = flow.finish("6 widgets built")        # clean completion
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ProcessStep:
    """A single step in a process flow — immutable snapshot."""

    id: str
    label: str
    status: str  # "active" | "completed" | "skipped"
    started_at: str = ""
    completed_at: str | None = None
    agent_name: str | None = None
    widget_type: str | None = None

    def as_completed(self, *, widget_type: str | None = None) -> ProcessStep:
        return ProcessStep(
            id=self.id,
            label=self.label,
            status="completed",
            started_at=self.started_at,
            completed_at=_now_iso(),
            agent_name=self.agent_name,
            widget_type=widget_type or self.widget_type,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "status": self.status,
            "agentName": self.agent_name,
            "widgetType": self.widget_type,
        }


@dataclass
class ProcessFlow:
    """Mutable process flow — tracks ordered steps and active agents.

    Invariant: at most one step has status="active" at any time.
    """

    request_id: str
    request_kind: str
    asset_symbol: str
    task_header: str
    steps: list[ProcessStep] = field(default_factory=list)
    agents_active: list[str] = field(default_factory=list)
    status: str = "active"  # "active" | "done" | "failed" | "stopped"
    completion_summary: str | None = None
    completion_header: str | None = None
    created_at: str = field(default_factory=_now_iso)

    @classmethod
    def create(
        cls,
        request_id: str,
        request_kind: str,
        asset_symbol: str,
        *,
        task_header: str = "",
    ) -> ProcessFlow:
        from chat.process_vocabulary import task_header_for_kind

        header = task_header or task_header_for_kind(request_kind, asset_symbol)
        return cls(
            request_id=request_id,
            request_kind=request_kind,
            asset_symbol=asset_symbol,
            task_header=header,
        )

    @property
    def active_step(self) -> ProcessStep | None:
        for step in self.steps:
            if step.status == "active":
                return step
        return None

    @property
    def completed_steps(self) -> list[ProcessStep]:
        return [s for s in self.steps if s.status == "completed"]

    def begin_step(
        self,
        step_id: str,
        *,
        label: str = "",
        agent_name: str | None = None,
    ) -> ProcessFlow:
        """Mark step as active, completing any previously active step."""
        from chat.process_vocabulary import step_label as vocab_label

        resolved_label = label or vocab_label(step_id, "active")

        # Auto-complete the current active step
        new_steps: list[ProcessStep] = []
        for s in self.steps:
            if s.status == "active":
                new_steps.append(s.as_completed())
            else:
                new_steps.append(s)

        new_steps.append(
            ProcessStep(
                id=step_id,
                label=resolved_label,
                status="active",
                started_at=_now_iso(),
                agent_name=agent_name,
            )
        )
        self.steps = new_steps
        return self

    def complete_step(
        self,
        step_id: str,
        *,
        widget_type: str | None = None,
    ) -> ProcessFlow:
        """Mark a specific step as completed."""
        from chat.process_vocabulary import step_label as vocab_label

        new_steps: list[ProcessStep] = []
        for s in self.steps:
            if s.id == step_id and s.status == "active":
                completed = ProcessStep(
                    id=s.id,
                    label=vocab_label(step_id, "completed"),
                    status="completed",
                    started_at=s.started_at,
                    completed_at=_now_iso(),
                    agent_name=s.agent_name,
                    widget_type=widget_type,
                )
                new_steps.append(completed)
            else:
                new_steps.append(s)
        self.steps = new_steps
        return self

    def set_agents(self, agents: list[str]) -> ProcessFlow:
        """Update currently active agents."""
        self.agents_active = list(agents)
        return self

    def finish(self, summary: str | None = None) -> ProcessFlow:
        """Mark the entire flow as done with a clean completion."""
        from chat.process_vocabulary import completion_header_for_kind

        # Complete any remaining active step
        new_steps: list[ProcessStep] = []
        for s in self.steps:
            if s.status == "active":
                new_steps.append(s.as_completed())
            else:
                new_steps.append(s)
        self.steps = new_steps
        self.status = "done"
        self.agents_active = []
        self.completion_summary = summary
        self.completion_header = completion_header_for_kind(
            self.request_kind, self.asset_symbol
        )
        return self

    def fail(self, error: str | None = None) -> ProcessFlow:
        """Mark the entire flow as failed."""
        self.status = "failed"
        self.agents_active = []
        self.completion_summary = error or "Process failed"
        return self

    def stop(self) -> ProcessFlow:
        """Mark the entire flow as stopped."""
        self.status = "stopped"
        self.agents_active = []
        return self

    def to_event_payload(self) -> dict[str, Any]:
        """Serialize to the process_step event payload for the frontend."""
        active = self.active_step
        is_terminal = self.status in ("done", "failed", "stopped")
        return {
            "event": "process_step",
            "requestId": self.request_id,
            "requestKind": self.request_kind,
            "assetSymbol": self.asset_symbol,
            "step": active.to_dict() if active else None,
            "completedSteps": [s.to_dict() for s in self.completed_steps],
            "agentsActive": list(self.agents_active),
            "taskHeader": self.task_header,
            "overallStatus": self.status,
            "completionSummary": self.completion_summary,
            "completionHeader": self.completion_header,
            "isTerminal": is_terminal,
        }
