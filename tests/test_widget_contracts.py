from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 11),
    reason="widget contract tests require Python 3.11+ in this environment",
)


def test_validate_confirm_payload_dict():
    from chat.widget_contracts import validate_widget_payload
    from widgets.html.confirm import ConfirmData

    payload = {
        "asset": "ETH",
        "side": "buy",
        "entry_price": 3000,
        "stop_loss": 2850,
        "take_profits": [{"label": "TP1", "price": 3200}],
        "allocation_pct": 5,
        "allocation_usd": 500,
        "risk_reward": 2.5,
        "plan_id": "p-1",
    }
    out = validate_widget_payload("CONFIRM", payload)
    assert isinstance(out, ConfirmData)


def test_validate_execution_widget_payloads():
    from chat.widget_contracts import validate_widget_payload
    from widgets.html.decision_trace import DecisionTraceData
    from widgets.html.risk_warning import RiskWarningData
    from widgets.html.trade_receipt import TradeReceiptData

    assert isinstance(validate_widget_payload("RISK_WARNING", {"asset": "ETH"}), RiskWarningData)
    trace = validate_widget_payload("DECISION_TRACE", {"asset": "ETH"})
    assert isinstance(trace, DecisionTraceData)
    assert isinstance(validate_widget_payload("TRADE_RECEIPT", {"asset": "ETH"}), TradeReceiptData)


def test_validate_position_and_setup_payloads():
    from chat.widget_contracts import validate_widget_payload
    from models.position import Position
    from models.trade_plan import TradePlan

    position = validate_widget_payload(
        "POSITION_STATUS",
        {
            "position_id": "pos-1",
            "plan_id": "plan-1",
            "asset": "ETH",
            "side": "buy",
            "status": "open",
        },
    )
    assert isinstance(position, Position)

    trade_plan = validate_widget_payload(
        "SETUP",
        {
            "plan_id": "plan-1",
            "asset": "ETH",
            "side": "buy",
            "timeframe": "1h",
            "allocation_pct": 4,
            "allocation_risk_units": 1,
            "entries": [{"price": 3000, "size_pct": 100, "order_type": "limit"}],
            "stop_loss": 2850,
            "take_profits": [{"price": 3200, "close_pct": 50, "label": "TP1"}],
            "expected_rr": 2.0,
            "thesis": "Momentum continuation",
            "invalidation": "Break below support",
            "cancel_conditions": ["News shock"],
            "snapshot_id": "snap-1",
        },
    )
    assert isinstance(trade_plan, TradePlan)
