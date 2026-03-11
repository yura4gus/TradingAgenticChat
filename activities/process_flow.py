"""Process flow context manager — universal wrapper for all request flows.

Provides ``FlowEmitter`` that manages the ProcessFlow lifecycle and
emits ``process_step`` events to the frontend via the message bus.

Usage::

    from activities.process_flow import process_flow

    async with process_flow(request_id, "dashboard", "BTC") as flow:
        await flow.step("quick_stats")          # → active step
        await send_widget(html, "QUICK_STATS")  # → widget appears
        await flow.complete("quick_stats", widget_type="QUICK_STATS")
        await flow.step("market_mood")          # → next active step
        # ... more steps ...
    # Auto-completes on clean exit, auto-fails on exception
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from chat.process_step import ProcessFlow
from chat.process_vocabulary import agent_display_name
from logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = get_logger(__name__)


class FlowEmitter:
    """Manages a ProcessFlow and emits process_step events on each transition."""

    def __init__(self, flow: ProcessFlow) -> None:
        self._flow = flow

    @property
    def flow(self) -> ProcessFlow:
        return self._flow

    @property
    def request_id(self) -> str:
        return self._flow.request_id

    @property
    def request_kind(self) -> str:
        return self._flow.request_kind

    @property
    def asset_symbol(self) -> str:
        return self._flow.asset_symbol

    async def step(
        self,
        step_id: str,
        *,
        label: str = "",
        agent_name: str | None = None,
    ) -> None:
        """Begin a new active step and emit the event."""
        self._flow.begin_step(step_id, label=label, agent_name=agent_name)
        await self._emit()

    async def complete(
        self,
        step_id: str,
        *,
        widget_type: str | None = None,
    ) -> None:
        """Complete a step (optionally noting the widget it produced) and emit."""
        self._flow.complete_step(step_id, widget_type=widget_type)
        await self._emit()

    async def step_and_complete(
        self,
        step_id: str,
        *,
        widget_type: str | None = None,
        label: str = "",
        agent_name: str | None = None,
    ) -> None:
        """Begin and immediately complete a step (for fast, atomic stages)."""
        self._flow.begin_step(step_id, label=label, agent_name=agent_name)
        self._flow.complete_step(step_id, widget_type=widget_type)
        await self._emit()

    async def set_agents(self, agent_ids: list[str]) -> None:
        """Update the list of currently active agents and emit."""
        display_names = [agent_display_name(a) for a in agent_ids]
        self._flow.set_agents(display_names)
        await self._emit()

    async def clear_agents(self) -> None:
        """Clear active agents and emit."""
        self._flow.set_agents([])
        await self._emit()

    async def finish(self, summary: str | None = None) -> None:
        """Mark flow as done with clean completion and emit."""
        self._flow.finish(summary)
        await self._emit()

    async def fail(self, error: str | None = None) -> None:
        """Mark flow as failed and emit."""
        self._flow.fail(error)
        await self._emit()

    async def _emit(self) -> None:
        """Send the current flow state to the frontend."""
        from chat.handlers.state_emitters import emit_process_step_event

        await emit_process_step_event(self._flow)


@asynccontextmanager
async def process_flow(
    request_id: str,
    request_kind: str,
    asset_symbol: str,
    *,
    task_header: str = "",
) -> AsyncIterator[FlowEmitter]:
    """Context manager for a complete process flow.

    On clean exit: auto-finishes the flow if not already terminal.
    On exception: marks the flow as failed.
    """
    flow = ProcessFlow.create(
        request_id,
        request_kind,
        asset_symbol,
        task_header=task_header,
    )
    emitter = FlowEmitter(flow)

    try:
        yield emitter
    except Exception as exc:
        if flow.status == "active":
            await emitter.fail(f"{type(exc).__name__}: {exc}")
        raise
    else:
        # Auto-finish only if still active (handler may have called finish() already)
        if flow.status == "active":
            completed_count = len(flow.completed_steps)
            summary = f"{completed_count} steps completed" if completed_count > 0 else None
            await emitter.finish(summary)
