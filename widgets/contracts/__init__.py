"""Widget contracts — data models, validation registry, and output contract.

Centralizes all widget type definitions and validation logic that was
previously spread across ``chat/widget_contracts.py`` and individual
widget files.

Key exports:
  - ``WidgetOutput`` — standardized renderer output
  - ``validate_widget_payload`` — type-safe payload validation
  - ``WIDGET_REGISTRY`` — widget_type → (model_class, renderer_fn) mapping
  - ``get_renderer`` — look up renderer function by widget type
"""

from widgets.contracts.registry import (  # noqa: F401
    WIDGET_REGISTRY,
    get_model_class,
    get_renderer,
    validate_widget_payload,
)
from widgets.html.contract import WidgetOutput  # noqa: F401
