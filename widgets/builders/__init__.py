"""Widget builders — produce WidgetOutput from raw data in a single call.

Combines validation, rendering, and metadata into a unified build step.

Key exports:
  - ``build_widget`` — generic builder: validate → render → WidgetOutput
  - ``build_widget_batch`` — build multiple widgets from pipeline payloads
"""

from widgets.builders.widget_builder import build_widget, build_widget_batch  # noqa: F401
