"""Backward-compatible re-exports — canonical location is ``runtime.requests.context``.

All new code should import from ``runtime.requests.context`` directly.
"""

from runtime.requests.context import (  # noqa: F401
    HandlerContext,
    _extract_request_meta,
    handler_span,
)
