"""Backward-compatible re-exports — canonical location is ``runtime.events.gateway``.

All new code should import from ``runtime.events.gateway`` directly.
"""

from runtime.events.gateway import app, create_gateway_app  # noqa: F401
