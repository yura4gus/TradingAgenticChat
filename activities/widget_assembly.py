"""Pipeline widget assembly activities — iterate, validate, render, send."""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from agents.contracts import PipelineRun
from chat.handlers.state_emitters import (
    _widget_completeness,
    _widget_sources,
    send_pipeline_summary,
    send_request_state,
    send_widget,
)
from runtime.session.state import save_coin_context
from chat.widget_contracts import validate_widget_payload
from logging_config import get_logger

logger = get_logger(__name__)


async def assemble_pipeline_widgets(
    run: PipelineRun,
    renderers: dict[str, Callable],
    order: list[str],
    stage_by_widget: dict[str, str],
    *,
    request_id: str,
    request_kind: str,
    asset_symbol: str,
    base_progress: int = 16,
    progress_range: int = 76,
    send_widget_fn: Callable | None = None,
) -> int:
    """Iterate pipeline widget payloads, validate, render, and send.

    Returns assembly duration in milliseconds.
    """
    _send = send_widget_fn or (lambda html, wt: send_widget(html, wt, asset_symbol))
    total = max(1, len(run.widget_payloads))
    t_asm = time.perf_counter()

    for idx, widget_type in enumerate(order, start=1):
        payload = run.widget_payloads.get(widget_type)
        if payload is None:
            continue
        payload = validate_widget_payload(widget_type, payload)
        progress = min(95, base_progress + int((idx / total) * progress_range))
        stage = stage_by_widget.get(widget_type, f"Building {widget_type.lower()}")
        await send_request_state(
            stage,
            progress=progress,
            request_kind=request_kind,
            request_id=request_id,
        )
        renderer = renderers[widget_type]
        await _send(renderer(payload), widget_type)

    return int((time.perf_counter() - t_asm) * 1000)


async def finalize_pipeline_run(
    run: PipelineRun,
    scenario: str,
    asset_symbol: str,
    assembly_ms: int,
    *,
    extra_payloads: dict[str, Any] | None = None,
    log_source_label: str | None = None,
) -> None:
    """Log metrics, send pipeline summary, and save coin context."""
    logger.info(
        "Pipeline stage metric",
        extra={
            "event": "pipeline_stage_metric",
            "scenario": scenario,
            "pipeline_run_id": run.run_id,
            "stage": "widget_assembly",
            "latency_ms": assembly_ms,
        },
    )
    run.stage_metrics_ms["widget_assembly"] = assembly_ms

    summary_payloads = dict(run.widget_payloads)
    if extra_payloads:
        summary_payloads.update(extra_payloads)

    sources = _widget_sources(summary_payloads)

    if log_source_label:
        logger.info(
            f"{log_source_label} data sources",
            extra={
                "event": f"{log_source_label.lower().replace(' ', '_')}_data_sources",
                "sources": sources,
                "asset": asset_symbol,
            },
        )

    await send_pipeline_summary(
        run_id=run.run_id,
        scenario=scenario,
        asset_symbol=asset_symbol,
        status="completed",
        stage_metrics_ms=run.stage_metrics_ms,
        widget_completeness=_widget_completeness(summary_payloads),
        widget_sources=sources,
    )
    await save_coin_context(asset_symbol)


async def handle_pipeline_error(
    scenario: str,
    asset_symbol: str,
    exc: Exception,
) -> None:
    """Send failure pipeline summary and error message."""
    from chat.message_bus import bus

    await send_pipeline_summary(
        run_id=uuid.uuid4().hex[:12],
        scenario=scenario,
        asset_symbol=asset_symbol,
        status="failed",
        error=type(exc).__name__,
    )
    await bus.send_message(f"{scenario.replace('_', ' ').title()} pipeline failed: {type(exc).__name__}")
