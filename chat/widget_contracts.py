"""Widget payload schema validation helpers."""

from __future__ import annotations

from typing import Any

from context.snapshot import ContextSnapshot
from models.position import Position
from models.trade_plan import TradePlan
from models.widgets import (
    FlowPressureCard,
    IndicatorsCard,
    LevelsCard,
    MarketMoodCard,
    NarrativePulseCard,
    PortfolioAnalysisCard,
    QuickStatsCard,
    WhaleTrackerCard,
)
from widgets.html.confirm import ConfirmData
from widgets.html.decision_trace import DecisionTraceData
from widgets.html.risk_warning import RiskWarningData
from widgets.html.trade_receipt import TradeReceiptData

_SCHEMAS = {
    "QUICK_STATS": QuickStatsCard,
    "MARKET_MOOD": MarketMoodCard,
    "FLOW_PRESSURE": FlowPressureCard,
    "LEVELS": LevelsCard,
    "INDICATORS": IndicatorsCard,
    "WHALE_TRACKER": WhaleTrackerCard,
    "NARRATIVE_PULSE": NarrativePulseCard,
    "PORTFOLIO_ANALYSIS": PortfolioAnalysisCard,
}


def validate_widget_payload(widget_type: str, payload: Any) -> Any:
    if widget_type == "SNAPSHOT":
        if isinstance(payload, ContextSnapshot):
            return payload
        if isinstance(payload, dict):
            return ContextSnapshot.model_validate(payload)
        return payload

    if widget_type == "SETUP":
        if isinstance(payload, TradePlan):
            return payload
        if isinstance(payload, dict):
            return TradePlan.model_validate(payload)
        return payload

    if widget_type == "CONFIRM":
        if isinstance(payload, ConfirmData):
            return payload
        if isinstance(payload, dict):
            return ConfirmData(**payload)
        return payload

    if widget_type == "RISK_WARNING":
        if isinstance(payload, RiskWarningData):
            return payload
        if isinstance(payload, dict):
            return RiskWarningData(**payload)
        return payload

    if widget_type == "DECISION_TRACE":
        if isinstance(payload, DecisionTraceData):
            return payload
        if isinstance(payload, dict):
            return DecisionTraceData(**payload)
        return payload

    if widget_type == "TRADE_RECEIPT":
        if isinstance(payload, TradeReceiptData):
            return payload
        if isinstance(payload, dict):
            return TradeReceiptData(**payload)
        return payload

    if widget_type == "POSITION_STATUS":
        if isinstance(payload, Position):
            return payload
        if isinstance(payload, dict):
            return Position.model_validate(payload)
        return payload

    schema = _SCHEMAS.get(widget_type)
    if not schema:
        return payload
    if isinstance(payload, schema):
        return payload
    if hasattr(payload, "model_dump"):
        return schema.model_validate(payload.model_dump())
    if isinstance(payload, dict):
        return schema.model_validate(payload)
    return payload
