"""Tests for CoinSession dataclass."""

from runtime.session.models import CoinSession


def test_create_empty():
    cs = CoinSession(symbol="BTC")
    assert cs.symbol == "BTC"
    assert cs.positions == {}
    assert cs.trade_setups == {}
    assert cs.state_events == []
    assert cs.pipeline_summaries == []
    assert cs.widget_stack == []
    assert cs.completion_state == "idle"
    assert cs.hydration_state == "empty"


def test_buffer_state_event_trims():
    cs = CoinSession(symbol="ETH")
    for i in range(200):
        cs.buffer_state_event({"i": i})
    assert len(cs.state_events) == 160
    assert cs.state_events[0]["i"] == 40


def test_append_pipeline_summary_trims():
    cs = CoinSession(symbol="SOL")
    for i in range(30):
        cs.append_pipeline_summary({"run": i})
    assert len(cs.pipeline_summaries) == 20
    assert cs.pipeline_summaries[0]["run"] == 10


def test_append_widget_trims():
    cs = CoinSession(symbol="BNB")
    for i in range(60):
        cs.append_widget({"html": f"<div>{i}</div>"})
    assert len(cs.widget_stack) == 50
    assert cs.widget_stack[0]["html"] == "<div>10</div>"


def test_pipeline_summary_property():
    cs = CoinSession(symbol="BTC")
    assert cs.pipeline_summary is None
    cs.append_pipeline_summary({"run": "a"})
    cs.append_pipeline_summary({"run": "b"})
    assert cs.pipeline_summary == {"run": "b"}


def test_roundtrip_serialization():
    cs = CoinSession(symbol="BTC")
    cs.positions = {"pos-1": {"side": "long"}}
    cs.last_snapshot = {"price": 100}
    cs.pending_plan = {"plan": "buy"}
    cs.trade_setups = {"setup-1": {"status": "active"}}
    cs.request_state = {"stage": "analyzing"}
    cs.flow_state = {"flow": "setup_flow"}
    cs.setup_state = {"setups": []}
    cs.buffer_state_event({"event": "test"})
    cs.append_pipeline_summary({"run": "x"})
    cs.append_widget({"html": "<div>w</div>"})
    cs.completion_state = "completed"
    cs.hydration_state = "full"

    data = cs.to_dict()
    restored = CoinSession.from_dict("BTC", data)

    assert restored.symbol == "BTC"
    assert restored.positions == {"pos-1": {"side": "long"}}
    assert restored.last_snapshot == {"price": 100}
    assert restored.pending_plan == {"plan": "buy"}
    assert restored.trade_setups == {"setup-1": {"status": "active"}}
    assert restored.request_state == {"stage": "analyzing"}
    assert restored.flow_state == {"flow": "setup_flow"}
    assert restored.setup_state == {"setups": []}
    assert restored.state_events == [{"event": "test"}]
    assert restored.pipeline_summaries == [{"run": "x"}]
    assert restored.widget_stack == [{"html": "<div>w</div>"}]
    assert restored.completion_state == "completed"
    assert restored.hydration_state == "full"


def test_from_dict_handles_empty():
    cs = CoinSession.from_dict("ARB", {})
    assert cs.symbol == "ARB"
    assert cs.positions == {}
    assert cs.state_events == []
    assert cs.pipeline_summaries == []
    assert cs.completion_state == "idle"


def test_from_dict_handles_none_lists():
    cs = CoinSession.from_dict(
        "ETH",
        {
            "pipeline_summaries": None,
            "state_events": None,
            "widget_stack": None,
        },
    )
    assert cs.pipeline_summaries == []
    assert cs.state_events == []
    assert cs.widget_stack == []
