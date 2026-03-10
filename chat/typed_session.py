"""Backward-compatible re-exports — canonical location is ``runtime.session.bindings``.

All new code should import from ``runtime.session.bindings`` directly.
"""

from runtime.session.bindings import TypedSession, typed_session  # noqa: F401
