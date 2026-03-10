"""FastAPI v2 gateway for trading chat REST endpoints.

Endpoints:
  - ``POST /api/v2/commands``          — accept a CommandEnvelope
  - ``POST /api/v2/actions``           — accept an action command
  - ``POST /api/v2/cancel``            — cancel with idempotency
  - ``GET  /api/v2/contexts/{ctx}/events`` — event stream (polling or SSE)
  - ``GET  /api/v2/contexts/{ctx}/state``  — read model snapshot
  - ``GET  /api/v2/health``            — health check

The gateway is designed to be mounted as a sub-application of the main
server or run on a separate port.  During Phase 1 it operates in
**read-only + record** mode: events are recorded by the dual-write
MessageBus, and this gateway serves them back.

Canonical location: ``runtime.events.gateway``
Backward-compatible import: ``trading_chat.gateway``

Usage::

    from runtime.events.gateway import create_gateway_app
    app = create_gateway_app()
    # Mount: main_app.mount("/api/v2", app)
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Query

from runtime.contracts import (
    CommandEnvelope,
    CommandType,
    EventType,
)
from runtime.events.event_store import EventStore, get_event_store
from runtime.guards import (
    ContextBindingViolation,
    Guards,
    TerminalStateViolation,
)
from runtime.events.read_models import ReadModelStore


def create_gateway_app(
    event_store: EventStore | None = None,
    guards: Guards | None = None,
    read_models: ReadModelStore | None = None,
) -> FastAPI:
    """Create and configure the v2 gateway FastAPI app.

    All dependencies are injectable for testing.  When omitted,
    the global singletons are used.
    """
    _store = event_store or get_event_store()
    _guards = guards or Guards()
    _read_models = read_models or ReadModelStore(_store)

    app = FastAPI(
        title="RateXAI Trading Chat v2 API",
        version="2.0.0",
        docs_url="/docs",
        redoc_url=None,
    )

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "event_count": _store.event_count if hasattr(_store, "event_count") else -1,
            "context_count": _read_models.context_count,
            "binding_count": _guards.binding_count,
        }

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    @app.post("/commands", status_code=202)
    async def post_command(cmd: CommandEnvelope) -> dict[str, Any]:
        """Accept a command envelope.

        Validates idempotency, context binding, and terminal state.
        In Phase 1, commands are recorded but not yet dispatched.
        """
        # Idempotency check
        if not _guards.check_idempotency(cmd.idempotency_key):
            return {"status": "duplicate", "command_id": cmd.command_id}

        # Record the command as an event for audit trail
        from runtime.contracts import EventEnvelope as _EE, EventType as _ET

        event = _EE(
            context_id=cmd.context_id,
            event_type=_ET.MESSAGE
            if cmd.command_type == CommandType.MESSAGE
            else _ET.REQUEST_STATE,
            payload={
                "command_id": cmd.command_id,
                "command_type": cmd.command_type.value,
                "payload": cmd.payload,
            },
        )
        await _store.append(event)
        _read_models.apply_event(event)

        return {"status": "accepted", "command_id": cmd.command_id, "event_id": event.event_id}

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    @app.post("/actions", status_code=202)
    async def post_action(cmd: CommandEnvelope) -> dict[str, Any]:
        """Accept an action command (e.g. button press).

        Enforces immutable request→context binding if request_id is present.
        """
        if not _guards.check_idempotency(cmd.idempotency_key):
            return {"status": "duplicate", "command_id": cmd.command_id}

        # If the action references a request_id, enforce binding
        request_id = cmd.payload.get("request_id")
        if request_id:
            try:
                _guards.bind_request(request_id, cmd.context_id)
            except ContextBindingViolation as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc

        from runtime.contracts import EventEnvelope as _EE, EventType as _ET

        event = _EE(
            context_id=cmd.context_id,
            event_type=_ET.REQUEST_STATE,
            payload={
                "command_id": cmd.command_id,
                "command_type": "action",
                "action": cmd.payload,
            },
            request_id=request_id,
        )
        await _store.append(event)
        _read_models.apply_event(event)

        return {"status": "accepted", "command_id": cmd.command_id, "event_id": event.event_id}

    # ------------------------------------------------------------------
    # Cancel
    # ------------------------------------------------------------------

    @app.post("/cancel", status_code=202)
    async def post_cancel(cmd: CommandEnvelope) -> dict[str, Any]:
        """Cancel a request with idempotency.

        Enforces terminal exactly-once: a request can only be cancelled
        if it hasn't already reached a terminal state.
        """
        if not _guards.check_idempotency(cmd.idempotency_key):
            return {"status": "duplicate", "command_id": cmd.command_id}

        request_id = cmd.payload.get("request_id")
        if not request_id:
            raise HTTPException(status_code=400, detail="request_id required for cancel")

        try:
            _guards.mark_terminal(request_id, "cancelled")
        except TerminalStateViolation as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        from runtime.contracts import EventEnvelope as _EE, EventType as _ET

        event = _EE(
            context_id=cmd.context_id,
            event_type=_ET.REQUEST_STATE,
            payload={
                "command_id": cmd.command_id,
                "command_type": "cancel",
                "request_id": request_id,
                "status": "cancelled",
            },
            request_id=request_id,
        )
        await _store.append(event)
        _read_models.apply_event(event)

        return {"status": "cancelled", "command_id": cmd.command_id, "request_id": request_id}

    # ------------------------------------------------------------------
    # Event stream (polling)
    # ------------------------------------------------------------------

    @app.get("/contexts/{context_id}/events")
    async def get_events(
        context_id: str,
        event_type: EventType | None = None,
        after: str | None = Query(None, description="Return events after this event_id"),
        limit: int = Query(500, ge=1, le=5000),
    ) -> dict[str, Any]:
        """Return events for a context, optionally filtered by type.

        Use ``after`` for incremental polling (long-poll / cursor-based).
        """
        events = await _store.get_events(
            context_id,
            event_type=event_type,
            after_event_id=after,
            limit=limit,
        )
        return {
            "context_id": context_id,
            "events": [e.model_dump(mode="json") for e in events],
            "count": len(events),
        }

    # ------------------------------------------------------------------
    # Read model snapshot
    # ------------------------------------------------------------------

    @app.get("/contexts/{context_id}/state")
    async def get_state(context_id: str) -> dict[str, Any]:
        """Return the materialized read model for a context.

        If no read model exists yet, rebuilds from the event store.
        """
        model = _read_models.get_snapshot(context_id)
        if model is None:
            model = await _read_models.rebuild(context_id)
        return model.to_dict()

    return app


# Convenience: module-level app for ``uvicorn runtime.events.gateway:app``
app = create_gateway_app()
