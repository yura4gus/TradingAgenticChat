"""Structured logging configuration for RateXAI Trading Chat.

Provides:
  - ``setup_logging()`` — call once at startup (in ``app.py``)
  - ``get_logger(name)`` — returns stdlib logger (same as ``logging.getLogger``)
  - ``bind_trace_id(trace_id)`` — set correlation ID for the current async context
  - ``get_trace_id()`` — retrieve the current trace_id (or ``"-"``)

JSON format (``LOG_FORMAT=json``) emits one JSON object per line with:
  ``time``, ``level``, ``logger``, ``trace_id``, ``message``

Text format (default) prepends ``[trace_id]`` when one is bound.

Usage in any module::

    from logging_config import get_logger
    logger = get_logger(__name__)

Call ``setup_logging()`` once at startup (in ``app.py``).
"""

from __future__ import annotations

import contextvars
import json as _json
import logging
import os
import sys

# ---------------------------------------------------------------------------
# Context variable for correlation / trace ID
# ---------------------------------------------------------------------------

_trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "trace_id",
    default="-",
)


def bind_trace_id(trace_id: str) -> contextvars.Token[str]:
    """Bind a trace_id to the current async context.

    Returns a token that can be used to reset the value.
    """
    return _trace_id_var.set(trace_id)


def get_trace_id() -> str:
    """Return the trace_id bound to the current async context (or ``"-"``)."""
    return _trace_id_var.get()


# ---------------------------------------------------------------------------
# Custom JSON formatter
# ---------------------------------------------------------------------------


class _JSONFormatter(logging.Formatter):
    """Emit each log record as a single-line JSON object.

    Fields: ``time``, ``level``, ``logger``, ``trace_id``, ``message``.
    Extra fields added via ``extra=`` are merged into the object.
    """

    def format(self, record: logging.LogRecord) -> str:
        obj: dict[str, object] = {
            "time": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "trace_id": _trace_id_var.get(),
            "message": record.getMessage(),
        }
        # Merge any extra fields the caller passed via `extra={...}`
        # Exclude stdlib internal keys to avoid noise.
        _STDLIB_KEYS = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
            "taskName",
        }
        for key, value in record.__dict__.items():
            if key not in _STDLIB_KEYS and not key.startswith("_"):
                obj[key] = value

        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            obj["exception"] = record.exc_text

        return _json.dumps(obj, default=str)


# ---------------------------------------------------------------------------
# Custom text formatter that includes trace_id
# ---------------------------------------------------------------------------


class _TextFormatter(logging.Formatter):
    """Standard text formatter that prepends ``[trace_id]`` when bound."""

    def format(self, record: logging.LogRecord) -> str:
        trace_id = _trace_id_var.get()
        if trace_id != "-":
            record.trace_id = trace_id
            self._fmt = "%(asctime)s [%(levelname)s] %(name)s [%(trace_id)s]: %(message)s"
        else:
            self._fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        self._style._fmt = self._fmt
        return super().format(record)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def setup_logging() -> None:
    """Configure structured logging for the application.

    Respects env vars:
        LOG_LEVEL  — DEBUG, INFO, WARNING, ERROR (default: INFO)
        LOG_FORMAT — "json" for structured JSON output (default: text)
    """
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    log_format = os.getenv("LOG_FORMAT", "text").lower()
    datefmt = "%Y-%m-%dT%H:%M:%S"

    root = logging.getLogger()
    root.setLevel(level)

    # Remove existing handlers to avoid duplicates on re-init
    for handler in root.handlers[:]:
        root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)

    if log_format == "json":
        handler.setFormatter(_JSONFormatter(datefmt=datefmt))
    else:
        handler.setFormatter(_TextFormatter(datefmt=datefmt))

    root.addHandler(handler)

    # Quiet noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("socketio").setLevel(logging.WARNING)
    logging.getLogger("engineio").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a stdlib logger for the given module name.

    Identical to ``logging.getLogger(name)`` — provided as a convenience
    import so modules only need ``from logging_config import get_logger``.
    """
    return logging.getLogger(name)
