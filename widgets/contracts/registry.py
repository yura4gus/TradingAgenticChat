"""Widget registry — maps widget types to model classes and renderers.

Provides a single source of truth for widget type → model class → renderer
relationships. Replaces the hard-coded validation logic from
``chat/widget_contracts.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from context.snapshot import ContextSnapshot
from models.position import Position
from models.trade_plan import TradePlan
from models.widgets import (
    BtcAnalysisCard,
    FlowPressureCard,
    IndicatorsCard,
    LevelsCard,
    MarketMoodCard,
    NarrativePulseCard,
    PortfolioAnalysisCard,
    QuickStatsCard,
    TokenOnchainCard,
    WhaleTrackerCard,
)
from widgets.html.confirm import ConfirmData
from widgets.html.decision_trace import DecisionTraceData
from widgets.html.risk_warning import RiskWarningData
from widgets.html.trade_receipt import TradeReceiptData


@dataclass(frozen=True)
class WidgetSpec:
    """Specification for a single widget type."""

    widget_type: str
    model_class: type
    renderer: Callable | None = None
    is_pydantic: bool = True


def _build_registry() -> dict[str, WidgetSpec]:
    """Build the widget registry with lazy renderer imports."""
    from widgets.html import (
        render_btc_analysis_html,
        render_compare_html,
        render_confirm_html,
        render_decision_trace_html,
        render_flow_pressure_html,
        render_idea_card_html,
        render_indicators_html,
        render_levels_html,
        render_market_mood_html,
        render_narrative_pulse_html,
        render_orders_status_html,
        render_portfolio_analysis_html,
        render_position_status_html,
        render_quick_stats_html,
        render_risk_warning_html,
        render_setup_card_html,
        render_snapshot_html,
        render_token_onchain_html,
        render_trade_receipt_html,
        render_whale_tracker_html,
    )

    return {
        # Pydantic models from models/widgets.py
        "QUICK_STATS": WidgetSpec("QUICK_STATS", QuickStatsCard, render_quick_stats_html),
        "MARKET_MOOD": WidgetSpec("MARKET_MOOD", MarketMoodCard, render_market_mood_html),
        "FLOW_PRESSURE": WidgetSpec("FLOW_PRESSURE", FlowPressureCard, render_flow_pressure_html),
        "LEVELS": WidgetSpec("LEVELS", LevelsCard, render_levels_html),
        "INDICATORS": WidgetSpec("INDICATORS", IndicatorsCard, render_indicators_html),
        "WHALE_TRACKER": WidgetSpec("WHALE_TRACKER", WhaleTrackerCard, render_whale_tracker_html),
        "NARRATIVE_PULSE": WidgetSpec(
            "NARRATIVE_PULSE", NarrativePulseCard, render_narrative_pulse_html
        ),
        "PORTFOLIO_ANALYSIS": WidgetSpec(
            "PORTFOLIO_ANALYSIS", PortfolioAnalysisCard, render_portfolio_analysis_html
        ),
        "BTC_ANALYSIS": WidgetSpec("BTC_ANALYSIS", BtcAnalysisCard, render_btc_analysis_html),
        "TOKEN_ONCHAIN": WidgetSpec(
            "TOKEN_ONCHAIN", TokenOnchainCard, render_token_onchain_html
        ),
        # Pydantic models from other modules
        "SNAPSHOT": WidgetSpec("SNAPSHOT", ContextSnapshot, render_snapshot_html),
        "SETUP": WidgetSpec("SETUP", TradePlan, render_setup_card_html),
        "POSITION_STATUS": WidgetSpec(
            "POSITION_STATUS", Position, render_position_status_html
        ),
        # Dataclass models from widget files
        "CONFIRM": WidgetSpec("CONFIRM", ConfirmData, render_confirm_html, is_pydantic=False),
        "RISK_WARNING": WidgetSpec(
            "RISK_WARNING", RiskWarningData, render_risk_warning_html, is_pydantic=False
        ),
        "DECISION_TRACE": WidgetSpec(
            "DECISION_TRACE", DecisionTraceData, render_decision_trace_html, is_pydantic=False
        ),
        "TRADE_RECEIPT": WidgetSpec(
            "TRADE_RECEIPT", TradeReceiptData, render_trade_receipt_html, is_pydantic=False
        ),
        # Widget types with renderers but no standard model
        "COMPARE": WidgetSpec("COMPARE", type(None), render_compare_html, is_pydantic=False),
        "IDEA_CARD": WidgetSpec("IDEA_CARD", type(None), render_idea_card_html, is_pydantic=False),
        "ORDERS_STATUS": WidgetSpec(
            "ORDERS_STATUS", type(None), render_orders_status_html, is_pydantic=False
        ),
    }


# Lazy singleton — built on first access
_registry: dict[str, WidgetSpec] | None = None


def _get_registry() -> dict[str, WidgetSpec]:
    global _registry
    if _registry is None:
        _registry = _build_registry()
    return _registry


# --- Public API ---


WIDGET_REGISTRY: dict[str, WidgetSpec] = {}  # populated on first use via property-like access


def get_model_class(widget_type: str) -> type | None:
    """Return the model class for a widget type, or None."""
    spec = _get_registry().get(widget_type)
    if spec and spec.model_class is not type(None):
        return spec.model_class
    return None


def get_renderer(widget_type: str) -> Callable | None:
    """Return the renderer function for a widget type, or None."""
    spec = _get_registry().get(widget_type)
    return spec.renderer if spec else None


def validate_widget_payload(widget_type: str, payload: Any) -> Any:
    """Validate and coerce a widget payload to its canonical model type.

    This is the canonical implementation. ``chat/widget_contracts.py``
    re-exports this function for backward compatibility.
    """
    spec = _get_registry().get(widget_type)
    if spec is None:
        return payload

    model = spec.model_class
    if model is type(None):
        return payload

    # Already the correct type
    if isinstance(payload, model):
        return payload

    # Dict → model
    if isinstance(payload, dict):
        if spec.is_pydantic:
            return model.model_validate(payload)
        return model(**payload)

    # Pydantic model → dump + validate
    if spec.is_pydantic and hasattr(payload, "model_dump"):
        return model.model_validate(payload.model_dump())

    return payload
