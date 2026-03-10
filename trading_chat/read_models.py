"""Backward-compatible re-exports — canonical location is ``runtime.events.read_models``.

All new code should import from ``runtime.events.read_models`` directly.
"""

from runtime.events.read_models import (  # noqa: F401
    ContextReadModel,
    ReadModelStore,
)
