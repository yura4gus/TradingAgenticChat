"""LLM summary generation activities."""

from __future__ import annotations

from typing import Any

from chat.message_bus import bus


async def generate_summary_if_available(
    mcp: Any,
    widget_type: str,
    symbol: str,
    data: dict,
) -> str | None:
    """Generate an LLM summary if research provider is available.

    Returns the summary text or None.
    """
    if not mcp.has_llm_research:
        return None
    return await mcp.generate_summary(widget_type, symbol, data)


async def generate_and_send_summary(
    mcp: Any,
    widget_type: str,
    symbol: str,
    data: dict,
) -> str | None:
    """Generate an LLM summary and send it via message bus if non-empty."""
    summary = await generate_summary_if_available(mcp, widget_type, symbol, data)
    if summary:
        await bus.send_message(summary)
    return summary


async def fetch_with_llm_fallback(
    mcp: Any,
    widget_type: str,
    symbol: str,
    schema_key: str,
    prompt: str,
    model_cls: type,
    mock_fn,
    *,
    raw_to_model=None,
) -> Any:
    """Try LLM research to generate widget data, fall back to mock.

    Args:
        mcp: The MCP service provider.
        widget_type: Widget type key (e.g. "RISK_WARNING").
        symbol: Asset symbol.
        schema_key: Key in WIDGET_SCHEMAS dict.
        prompt: Prompt for LLM generation.
        model_cls: Pydantic/dataclass to instantiate from raw data.
        mock_fn: Callable returning mock data (no args).
        raw_to_model: Optional callable(raw) -> model. If None, uses model_cls(**raw).

    Returns:
        An instance of model_cls or the mock fallback.
    """
    result = None
    if mcp.has_llm_research:
        from llm.research import WIDGET_SCHEMAS

        raw = await mcp._llm_research.generate_widget_data(
            widget_type,
            symbol,
            WIDGET_SCHEMAS[schema_key],
            prompt,
        )
        if raw:
            try:
                result = raw_to_model(raw) if raw_to_model else model_cls(**raw)
            except Exception:
                pass
    if result is None:
        result = mock_fn()
    return result
