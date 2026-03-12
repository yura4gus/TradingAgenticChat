"""Process flow context manager — universal wrapper for all request flows.

Provides ``FlowEmitter`` that manages the ProcessFlow lifecycle and
emits ``process_step`` events to the frontend via the message bus.

Process UX V2: Also integrates ``SourceTracker`` and emits a unified
``RequestRecord`` on completion.

Usage::

    from activities.process_flow import process_flow

    async with process_flow(request_id, "dashboard", "BTC") as flow:
        await flow.step("quick_stats")          # → active step
        await send_widget(html, "QUICK_STATS")  # → widget appears
        await flow.complete("quick_stats", widget_type="QUICK_STATS")
        await flow.step("market_mood")          # → next active step
        # ... more steps ...
    # Auto-completes on clean exit, auto-fails on exception
    # Emits request_record with full process trail
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from chat.process_step import ProcessFlow
from chat.process_vocabulary import agent_display_name
from chat.source_tracker import SourceTracker, request_source_tracker
from logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = get_logger(__name__)


class FlowEmitter:
    """Manages a ProcessFlow and emits process_step events on each transition."""

    def __init__(self, flow: ProcessFlow, source_tracker: SourceTracker | None = None) -> None:
        self._flow = flow
        self._source_tracker = source_tracker
        self._start_time = time.monotonic()
        self._widgets_built: list[str] = []
        self._outcome: str = ""  # #8: interpretive bottom-line summary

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

    @property
    def source_tracker(self) -> SourceTracker | None:
        return self._source_tracker

    def record_widget(self, widget_type: str) -> None:
        """Track a widget built during this flow."""
        if widget_type and widget_type not in self._widgets_built:
            self._widgets_built.append(widget_type)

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
        if widget_type:
            self.record_widget(widget_type)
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
        if widget_type:
            self.record_widget(widget_type)
        await self._emit()

    async def set_agents(self, agent_ids: list[str]) -> None:
        """Update the list of currently active agents and emit."""
        display_names = [agent_display_name(a) for a in agent_ids]
        self._flow.set_agents(display_names)
        if self._source_tracker:
            for aid in agent_ids:
                self._source_tracker.record_agent(agent_display_name(aid))
        await self._emit()

    async def clear_agents(self) -> None:
        """Clear active agents and emit."""
        self._flow.set_agents([])
        await self._emit()

    async def finish(
        self,
        summary: str | None = None,
        *,
        outcome: str = "",
    ) -> None:
        """Mark flow as done with clean completion and emit.

        Args:
            summary: Technical completion summary (e.g. "3 steps completed").
            outcome: #8 — Interpretive bottom-line summary of what the system
                found (e.g. "BTC bullish with rising whale accumulation").

        Sequence (#2/#7):
        1. Mark flow done
        2. Emit process_step(done) to frontend
        3. Emit request_record (persistent history)
        4. Complete request lifecycle (cleanup)
        """
        if outcome:
            self._outcome = outcome
        self._flow.finish(summary)
        await self._emit()
        await self._emit_request_record()
        await self._complete_lifecycle()

    async def fail(self, error: str | None = None) -> None:
        """Mark flow as failed and emit."""
        self._flow.fail(error)
        await self._emit()
        await self._emit_request_record()
        await self._complete_lifecycle()

    async def _emit(self) -> None:
        """Send the current flow state to the frontend."""
        from chat.handlers.state_emitters import emit_process_step_event

        await emit_process_step_event(self._flow)

    async def _emit_request_record(self) -> None:
        """Build and emit a unified RequestRecord on flow completion."""
        try:
            from chat.handlers.state_emitters import emit_request_record

            await emit_request_record(
                self._flow, self._source_tracker, self._widgets_built,
                self._start_time, outcome=self._outcome,
            )
        except Exception:
            logger.debug("Failed to emit request record for %s", self._flow.request_id)

    async def _complete_lifecycle(self) -> None:
        """Complete request lifecycle AFTER record emission (#2/#7)."""
        try:
            from chat.handlers.state_emitters import complete_request_lifecycle

            await complete_request_lifecycle(self._flow.request_id, self._flow.asset_symbol)
        except Exception:
            logger.debug("Failed to complete lifecycle for %s", self._flow.request_id)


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
    Also manages a SourceTracker for the request's async context.
    """
    flow = ProcessFlow.create(
        request_id,
        request_kind,
        asset_symbol,
        task_header=task_header,
    )

    # Register request as active so the completion gate in
    # emit_process_step_event() allows active events through.
    resolved = (asset_symbol or "").upper()
    if resolved and request_id:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(resolved)
        if cs.active_request_id is None or cs.completion_state == "done":
            cs.start_request(request_id)

    with request_source_tracker(request_id) as tracker:
        emitter = FlowEmitter(flow, source_tracker=tracker)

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
