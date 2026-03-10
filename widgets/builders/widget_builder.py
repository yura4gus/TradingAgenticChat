"""Generic widget builder — validate → render → WidgetOutput."""

from __future__ import annotations

from typing import Any, Callable

from widgets.contracts.registry import get_renderer, validate_widget_payload
from widgets.html.contract import WidgetOutput


def build_widget(
    widget_type: str,
    payload: Any,
    *,
    asset: str = "",
    data_source: str = "mock",
    include_styles: bool = True,
    renderer: Callable | None = None,
    extra_renderer_kwargs: dict | None = None,
) -> WidgetOutput:
    """Validate payload, render HTML, and return a WidgetOutput.

    Args:
        widget_type: Widget kind (e.g. "MARKET_MOOD").
        payload: Raw or validated widget data.
        asset: Asset symbol.
        data_source: Where the data came from ("live", "mcp", "mock", etc.).
        include_styles: Whether to include CSS in the rendered HTML.
        renderer: Override renderer function. If None, looks up from registry.
        extra_renderer_kwargs: Extra kwargs passed to the renderer.

    Returns:
        A WidgetOutput with rendered HTML and metadata.
    """
    validated = validate_widget_payload(widget_type, payload)

    render_fn = renderer or get_renderer(widget_type)
    if render_fn is None:
        raise ValueError(f"No renderer registered for widget type: {widget_type}")

    kwargs = extra_renderer_kwargs or {}
    try:
        html = render_fn(validated, include_styles=include_styles, **kwargs)
    except TypeError:
        # Some renderers don't accept include_styles
        html = render_fn(validated, **kwargs)

    # Compute payload completeness
    completeness = _compute_completeness(validated)

    return WidgetOutput(
        html=str(html),
        widget_type=widget_type,
        asset=asset,
        data_source=data_source,
        payload_completeness=completeness,
    )


def build_widget_batch(
    widget_payloads: dict[str, Any],
    order: list[str],
    *,
    asset: str = "",
    data_source: str = "mock",
    renderers: dict[str, Callable] | None = None,
) -> list[WidgetOutput]:
    """Build multiple widgets from pipeline payloads.

    Args:
        widget_payloads: Mapping of widget_type → payload data.
        order: Ordered list of widget types to build.
        asset: Asset symbol for all widgets.
        data_source: Default data source.
        renderers: Optional override renderers by widget type.

    Returns:
        List of WidgetOutput in the specified order (skips missing payloads).
    """
    outputs = []
    include_styles = True

    for widget_type in order:
        payload = widget_payloads.get(widget_type)
        if payload is None:
            continue

        renderer = (renderers or {}).get(widget_type)
        output = build_widget(
            widget_type,
            payload,
            asset=asset,
            data_source=data_source,
            include_styles=include_styles,
            renderer=renderer,
        )
        outputs.append(output)
        include_styles = False  # Only first widget includes styles

    return outputs


def _compute_completeness(payload: Any) -> float:
    """Estimate how complete a payload is (0.0–1.0)."""
    if payload is None:
        return 0.0

    if hasattr(payload, "model_fields"):
        # Pydantic model
        fields = payload.model_fields
        if not fields:
            return 1.0
        filled = sum(1 for f in fields if getattr(payload, f, None) is not None)
        return round(filled / len(fields), 2)

    if hasattr(payload, "__dataclass_fields__"):
        fields = payload.__dataclass_fields__
        if not fields:
            return 1.0
        filled = sum(1 for f in fields if getattr(payload, f, None) is not None)
        return round(filled / len(fields), 2)

    if isinstance(payload, dict):
        if not payload:
            return 0.0
        filled = sum(1 for v in payload.values() if v is not None)
        return round(filled / len(payload), 2)

    return 1.0
