"""Structured handler & workflow context — entry/exit logging with correlation IDs.

Every handler/workflow invocation is wrapped with structured context that
includes ``trace_id``, ``sid``, ``asset``, ``request_id``, and ``handler``
in every log line emitted during execution.

Canonical location: ``runtime.requests.context``
Backward-compatible import: ``chat.handler_context``

Usage::

    from runtime.requests.context import handler_span, workflow_span

    async def handle_sentiment(asset, profile, params):
        async with handler_span("sentiment", asset, params) as ctx:
            request_id = ctx.request_id
            # ... all log lines inside get structured context ...

    async def run_dashboard(asset, profile, request_id, request_kind):
        async with workflow_span("dashboard", asset.symbol, request_id, request_kind) as ctx:
            # ... structured logging context available ...

The context managers:
  1. Extract/bind ``request_id``, ``request_kind``, ``asset_symbol``, ``session_id``
  2. Log a structured entry event
  3. Yield a ``HandlerContext`` with the extracted metadata
  4. Log a structured exit event (with duration and success/failure)
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from runtime.session.adapter import get_current_sid
from logging_config import get_logger, get_trace_id

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from models.asset import Asset

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Pipeline asset contextvar — scoped per asyncio Task.
# When a handler/workflow sets this, all downstream code in the same Task
# (including bus.send_message, bus.send_state, etc.) can read the correct
# asset even if the user has switched coins in the meantime.
# ---------------------------------------------------------------------------

_pipeline_asset: ContextVar[str] = ContextVar("pipeline_asset", default="")


def get_pipeline_asset() -> str:
    """Return the asset symbol bound to the current pipeline context."""
    return _pipeline_asset.get()


def set_pipeline_asset(symbol: str) -> None:
    """Bind asset symbol to the current async Task context."""
    _pipeline_asset.set((symbol or "").upper())


@dataclass(slots=True)
class HandlerContext:
    """Metadata available inside a handler span."""

    handler: str
    request_id: str
    request_kind: str
    asset_symbol: str
    trace_id: str
    sid: str | None

    def log_extra(self) -> dict[str, Any]:
        """Return a dict suitable for ``logger.info(..., extra=ctx.log_extra())``."""
        return {
            "handler": self.handler,
            "request_id": self.request_id,
            "request_kind": self.request_kind,
            "asset": self.asset_symbol,
            "trace_id": self.trace_id,
            "sid": self.sid or "-",
        }


def _extract_request_meta(
    params: dict[str, Any] | None,
    fallback_kind: str,
) -> tuple[str, str, str]:
    """Extract (request_id, request_kind, asset_symbol) from handler params.

    Mirrors the logic in ``handlers._request_meta()`` without duplicating it.
    """
    source = params or {}
    request_id = str(source.get("__request_id", "")).strip() or uuid.uuid4().hex[:10]
    request_kind = str(source.get("__request_kind", "")).strip() or fallback_kind
    asset_symbol = str(source.get("__asset_symbol", "")).strip()
    return request_id, request_kind, asset_symbol


@asynccontextmanager
async def handler_span(
    handler_name: str,
    asset: Asset | None = None,
    params: dict[str, Any] | None = None,
    *,
    fallback_kind: str = "",
) -> AsyncIterator[HandlerContext]:
    """Async context manager that logs handler entry/exit with structured context.

    Parameters
    ----------
    handler_name:
        Short name for the handler (e.g. ``"sentiment"``, ``"dashboard"``).
    asset:
        The asset passed to the handler (may be None for asset-less handlers).
    params:
        The params dict that carries ``__request_id``, ``__request_kind``, etc.
    fallback_kind:
        Used as ``request_kind`` if params don't contain one.
    """
    request_id, request_kind, param_asset = _extract_request_meta(
        params, fallback_kind or handler_name,
    )
    asset_symbol = (asset.symbol if asset else None) or param_asset or "-"

    ctx = HandlerContext(
        handler=handler_name,
        request_id=request_id,
        request_kind=request_kind,
        asset_symbol=asset_symbol,
        trace_id=get_trace_id(),
        sid=get_current_sid(),
    )

    # Bind asset to this Task's context — downstream bus calls use this
    # to detect cross-coin mismatch even if the user switches tabs.
    set_pipeline_asset(asset_symbol)

    t0 = time.monotonic()
    logger.info(
        "handler.enter %s [%s] asset=%s",
        handler_name,
        request_id,
        asset_symbol,
        extra=ctx.log_extra(),
    )

    error: BaseException | None = None
    try:
        yield ctx
    except BaseException as exc:
        error = exc
        raise
    finally:
        elapsed_ms = (time.monotonic() - t0) * 1000
        status = "error" if error else "ok"
        extra = {**ctx.log_extra(), "elapsed_ms": round(elapsed_ms, 1), "status": status}
        if error:
            extra["error"] = str(error)[:200]

        logger.info(
            "handler.exit %s [%s] status=%s elapsed=%.1fms",
            handler_name,
            request_id,
            status,
            elapsed_ms,
            extra=extra,
        )


# ---------------------------------------------------------------------------
# Workflow span — structured entry/exit for workflow functions
# ---------------------------------------------------------------------------


@asynccontextmanager
async def workflow_span(
    workflow_name: str,
    asset_symbol: str = "",
    request_id: str = "",
    request_kind: str = "",
) -> AsyncIterator[HandlerContext]:
    """Async context manager that logs workflow entry/exit with structured context.

    Similar to ``handler_span`` but designed for workflow functions that receive
    already-extracted ``request_id`` and ``request_kind`` directly (not from params).

    Parameters
    ----------
    workflow_name:
        Short name for the workflow (e.g. ``"dashboard"``, ``"trade_plan"``).
    asset_symbol:
        The asset symbol (e.g. ``"BTC"``).
    request_id:
        The request ID for correlation.
    request_kind:
        The request kind (e.g. ``"dashboard"``, ``"analyze"``).
    """
    ctx = HandlerContext(
        handler=f"workflow:{workflow_name}",
        request_id=request_id,
        request_kind=request_kind or workflow_name,
        asset_symbol=asset_symbol or "-",
        trace_id=get_trace_id(),
        sid=get_current_sid(),
    )

    # Bind asset to this Task's context (see handler_span for rationale).
    if asset_symbol and asset_symbol != "-":
        set_pipeline_asset(asset_symbol)

    t0 = time.monotonic()
    logger.info(
        "workflow.enter %s [%s] asset=%s",
        workflow_name,
        request_id,
        asset_symbol,
        extra={**ctx.log_extra(), "event": "workflow_enter"},
    )

    error: BaseException | None = None
    try:
        yield ctx
    except BaseException as exc:
        error = exc
        raise
    finally:
        elapsed_ms = (time.monotonic() - t0) * 1000
        status = "error" if error else "ok"
        extra = {
            **ctx.log_extra(),
            "event": "workflow_exit",
            "elapsed_ms": round(elapsed_ms, 1),
            "status": status,
        }
        if error:
            extra["error"] = str(error)[:200]

        logger.info(
            "workflow.exit %s [%s] status=%s elapsed=%.1fms",
            workflow_name,
            request_id,
            status,
            elapsed_ms,
            extra=extra,
        )
