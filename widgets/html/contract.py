"""Widget rendering contract — standardized output for all widget renderers.

Phase 5: Defines ``WidgetOutput``, the consistent structure returned by
every widget renderer function. This simplifies ``send_widget()``,
hydration, and debugging by ensuring uniform metadata.

Usage::

    from widgets.html.contract import WidgetOutput

    output = WidgetOutput(
        html=render_market_mood_html(payload),
        widget_type="MARKET_MOOD",
        asset="BTC",
        data_source="mcp",
        payload_completeness=0.95,
    )
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class WidgetOutput:
    """Standardized output of a widget renderer.

    Every ``render_*_html()`` function can return a ``WidgetOutput`` instead
    of a bare ``str``.  The ``html`` field carries the rendered markup,
    while the metadata fields make the output self-describing for the
    transport layer (``send_widget``), hydration replay, and debugging.

    Attributes:
        html: The rendered HTML string.
        widget_type: Widget kind identifier (e.g. ``"MARKET_MOOD"``).
        asset: Asset symbol the widget was rendered for.
        data_source: Where the payload data came from.
        payload_completeness: 0.0–1.0 indicating how complete the
            payload was (1.0 = all fields populated).
        metadata: Arbitrary extra metadata for debugging/tracing.
    """

    html: str
    widget_type: str
    asset: str = ""
    data_source: Literal["live", "mcp", "mock", "cached", "llm", "demo"] = "mock"
    payload_completeness: float = 1.0
    metadata: dict[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        """Return the HTML string for backward compatibility.

        Code that currently does ``str(render_result)`` or concatenates
        widget output will continue to work transparently.
        """
        return self.html
