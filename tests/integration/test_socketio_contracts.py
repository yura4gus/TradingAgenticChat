"""Socket.IO event contract tests — validate message schemas emitted by the bus.

Phase 3: Closes T-4 — validates that all emitted Socket.IO events match the
documented contract in docs/API.md.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from chat.message_bus import SocketIOMessageBus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_bus() -> tuple[SocketIOMessageBus, AsyncMock]:
    """Create a bus with a mock SIO server, patching get_current_sid."""
    bus = SocketIOMessageBus()
    mock_sio = MagicMock()
    mock_sio.emit = AsyncMock()
    bus.attach_sio(mock_sio)

    # Patch _get_sid to return a fake sid
    bus._get_sid = lambda: "test-sid"
    return bus, mock_sio


def _last_emit(mock_sio: AsyncMock) -> tuple[str, dict[str, Any]]:
    """Return (event_name, payload) of the last emit call."""
    call = mock_sio.emit.call_args_list[-1]
    return call[0][0], call[0][1]


# ---------------------------------------------------------------------------
# new_message contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_new_message_has_required_fields():
    """new_message events must have id, content, createdAt, author, type."""
    bus, sio = _make_bus()
    await bus.send_message("Hello world")

    event_name, payload = _last_emit(sio)
    assert event_name == "new_message"
    assert isinstance(payload["id"], str)
    assert len(payload["id"]) > 0
    assert payload["content"] == "Hello world"
    assert isinstance(payload["createdAt"], str)
    assert payload["author"] == "assistant"
    assert payload["type"] == "assistant_message"
    assert isinstance(payload["elements"], list)


@pytest.mark.asyncio
async def test_new_message_author_is_assistant():
    """Messages from send_message must have author=assistant."""
    bus, sio = _make_bus()
    await bus.send_message("test")
    _, payload = _last_emit(sio)
    assert payload["author"] == "assistant"


# ---------------------------------------------------------------------------
# element contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_widget_emits_element_event():
    """send_widget should emit an 'element' event before new_message."""
    bus, sio = _make_bus()
    await bus.send_widget("<div>test</div>", "DASHBOARD", "BTC")

    # First emit should be element, second should be new_message
    calls = sio.emit.call_args_list
    assert len(calls) == 2
    assert calls[0][0][0] == "element"
    assert calls[1][0][0] == "new_message"


@pytest.mark.asyncio
async def test_element_has_required_fields():
    """Element events must have id, type, name, display, props."""
    bus, sio = _make_bus()
    await bus.send_widget("<div>card</div>", "MOOD", "ETH")

    element = sio.emit.call_args_list[0][0][1]
    assert isinstance(element["id"], str)
    assert element["type"] == "custom"
    assert element["name"] == "WidgetCard"
    assert element["display"] == "inline"
    assert "html" in element["props"]
    assert element["props"]["widgetType"] == "MOOD"
    assert element["props"]["asset"] == "ETH"


# ---------------------------------------------------------------------------
# state event contract (__RX_STATE__)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_state_event_uses_rx_state_prefix():
    """send_state must embed payload as __RX_STATE__:<json> in step output."""
    bus, sio = _make_bus()
    payload = {"event": "credits_state", "balance": 95}
    await bus.send_state(payload)

    _, msg = _last_emit(sio)
    assert msg["type"] == "tool"
    assert msg["name"] == "State"
    assert msg["output"].startswith("__RX_STATE__:")

    # Parse the JSON part
    json_str = msg["output"][len("__RX_STATE__:"):]
    parsed = json.loads(json_str)
    assert parsed["event"] == "credits_state"
    assert parsed["balance"] == 95


@pytest.mark.asyncio
async def test_state_event_has_id_and_timestamp():
    """State events must have id and createdAt."""
    bus, sio = _make_bus()
    await bus.send_state({"event": "process_state", "status": "done"})

    _, msg = _last_emit(sio)
    assert isinstance(msg["id"], str)
    assert isinstance(msg["createdAt"], str)


# ---------------------------------------------------------------------------
# action contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_action_emits_action_events():
    """ask_action should emit action events with correct fields."""
    bus, sio = _make_bus()
    actions = [
        {"name": "confirm_execute", "label": "Execute", "payload": {"planId": "p1"}},
        {"name": "cancel", "label": "Cancel", "payload": {}},
    ]
    await bus.ask_action("Choose an action:", actions)

    calls = sio.emit.call_args_list
    # 1 new_message + 2 action events = 3 calls
    assert len(calls) == 3

    # First call is the message
    assert calls[0][0][0] == "new_message"

    # Second and third are actions
    action1 = calls[1][0][1]
    assert calls[1][0][0] == "action"
    assert isinstance(action1["id"], str)
    assert action1["name"] == "confirm_execute"
    assert action1["label"] == "Execute"
    assert action1["payload"] == {"planId": "p1"}
    assert action1["forId"] == calls[0][0][1]["id"]  # linked to message

    action2 = calls[2][0][1]
    assert action2["name"] == "cancel"
    assert action2["label"] == "Cancel"


# ---------------------------------------------------------------------------
# step output contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_step_output_has_tool_type():
    """send_step_output should emit a tool-type message."""
    bus, sio = _make_bus()
    await bus.send_step_output("Analysis", "Processing BTC data...")

    _, msg = _last_emit(sio)
    assert msg["type"] == "tool"
    assert msg["name"] == "Analysis"
    assert msg["output"] == "Processing BTC data..."


# ---------------------------------------------------------------------------
# State event schema validation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "event_type,required_fields",
    [
        ("process_state", ["requestId", "status"]),
        ("flow_state", ["flow", "status"]),
        ("credits_state", ["balance"]),
        ("asset_state", ["symbol"]),
        ("profile_state", ["style"]),
        ("llm_state", ["provider", "model"]),
        ("setup_state", ["setups"]),
        ("pipeline_run_summary", ["runId", "scenario", "status"]),
    ],
)
async def test_state_event_schema_roundtrip(event_type: str, required_fields: list[str]):
    """State event payloads must survive JSON serialization with required fields."""
    bus, sio = _make_bus()
    payload: dict[str, Any] = {"event": event_type}
    for field in required_fields:
        if field in ("balance",):
            payload[field] = 100
        elif field in ("setups",):
            payload[field] = []
        else:
            payload[field] = f"test-{field}"

    await bus.send_state(payload)

    _, msg = _last_emit(sio)
    json_str = msg["output"][len("__RX_STATE__:"):]
    parsed = json.loads(json_str)

    assert parsed["event"] == event_type
    for field in required_fields:
        assert field in parsed, f"Missing required field '{field}' in {event_type}"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_emit_without_sid():
    """Bus should silently skip emit when no sid is available."""
    bus = SocketIOMessageBus()
    mock_sio = MagicMock()
    mock_sio.emit = AsyncMock()
    bus.attach_sio(mock_sio)
    bus._get_sid = lambda: None

    await bus.send_message("test")
    mock_sio.emit.assert_not_called()


@pytest.mark.asyncio
async def test_no_emit_without_sio():
    """Bus should silently skip emit when sio is not attached."""
    bus = SocketIOMessageBus()
    bus._get_sid = lambda: "test-sid"

    # Should not raise
    await bus.send_message("test")
    await bus.send_widget("<div>test</div>")
    await bus.send_state({"event": "test"})


@pytest.mark.asyncio
async def test_unique_message_ids():
    """Each message must have a unique ID."""
    bus, sio = _make_bus()
    await bus.send_message("first")
    await bus.send_message("second")

    calls = sio.emit.call_args_list
    id1 = calls[0][0][1]["id"]
    id2 = calls[1][0][1]["id"]
    assert id1 != id2
