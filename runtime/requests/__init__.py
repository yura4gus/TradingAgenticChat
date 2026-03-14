"""Runtime request context — handler spans, lifecycle, and correlation.

Canonical location for request-scoped concerns.
"""

from runtime.requests.context import (
    HandlerContext,
    handler_span,
    workflow_span,
    _extract_request_meta,
)

__all__ = [
    "HandlerContext",
    "handler_span",
    "workflow_span",
    "_extract_request_meta",
]
