"""Tests for trading_chat.contracts — EventEnvelope & CommandEnvelope."""

from __future__ import annotations

from datetime import timezone

from trading_chat.contracts import (
    CommandEnvelope,
    CommandType,
    EventEnvelope,
    EventType,
    TerminalStatus,
)


def test_event_envelope_defaults():
    e = EventEnvelope(context_id="coin:ETH", event_type=EventType.MESSAGE, payload={"text": "hi"})
    assert e.context_id == "coin:ETH"
    assert e.event_type == EventType.MESSAGE
    assert e.payload == {"text": "hi"}
    assert e.event_id  # auto-generated
    assert e.created_at.tzinfo == timezone.utc
    assert e.request_id is None


def test_event_envelope_with_request_id():
    e = EventEnvelope(
        context_id="coin:BTC",
        event_type=EventType.REQUEST_STATE,
        payload={"status": "done"},
        request_id="r-123",
    )
    assert e.request_id == "r-123"


def test_event_envelope_is_frozen():
    e = EventEnvelope(context_id="coin:ETH", event_type=EventType.MESSAGE)
    try:
        e.context_id = "coin:BTC"
        assert False, "Should have raised"
    except Exception:
        pass


def test_command_envelope_defaults():
    c = CommandEnvelope(
        context_id="coin:ETH",
        command_type=CommandType.MESSAGE,
        payload={"text": "analyze ETH"},
    )
    assert c.context_id == "coin:ETH"
    assert c.command_type == CommandType.MESSAGE
    assert c.command_id  # auto-generated
    assert c.idempotency_key  # auto-generated


def test_command_envelope_explicit_idempotency():
    c = CommandEnvelope(
        context_id="coin:ETH",
        command_type=CommandType.ACTION,
        idempotency_key="my-key-1",
    )
    assert c.idempotency_key == "my-key-1"


def test_event_type_values():
    assert EventType.REQUEST_STATE.value == "request_state"
    assert EventType.WIDGET.value == "widget"
    assert EventType.MESSAGE.value == "message"


def test_command_type_values():
    assert CommandType.MESSAGE.value == "message"
    assert CommandType.ACTION.value == "action"
    assert CommandType.CANCEL.value == "cancel"


def test_terminal_status_values():
    assert TerminalStatus.DONE.value == "done"
    assert TerminalStatus.FAILED.value == "failed"
    assert TerminalStatus.CANCELLED.value == "cancelled"
    assert TerminalStatus.STOPPED.value == "stopped"


def test_event_envelope_serialization():
    e = EventEnvelope(
        event_id="ev-1",
        context_id="coin:ETH",
        event_type=EventType.FLOW_STATE,
        payload={"phase": "analysis"},
    )
    d = e.model_dump(mode="json")
    assert d["event_id"] == "ev-1"
    assert d["context_id"] == "coin:ETH"
    assert d["event_type"] == "flow_state"
    assert d["payload"] == {"phase": "analysis"}
    assert "created_at" in d


def test_command_envelope_serialization():
    c = CommandEnvelope(
        command_id="cmd-1",
        context_id="portfolio:main",
        command_type=CommandType.CONTEXT_SWITCH,
        payload={"target": "coin:BTC"},
        idempotency_key="idem-1",
    )
    d = c.model_dump(mode="json")
    assert d["command_id"] == "cmd-1"
    assert d["command_type"] == "context_switch"
    assert d["idempotency_key"] == "idem-1"
