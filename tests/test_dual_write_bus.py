"""Tests for the DualWriteMessageBus — Phase 1 dual-write behavior."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock

from chat.message_bus import DualWriteMessageBus, MessageBus
from trading_chat.event_store import MemoryEventStore, reset_event_store, get_event_store
from trading_chat.contracts import EventType


class FakeBus(MessageBus):
    """Test double that records calls without side effects."""

    def __init__(self):
        self.messages: list[str] = []
        self.widgets: list[tuple] = []
        self.states: list[dict] = []
        self.steps: list[tuple] = []
        self.action_prompts: list[tuple] = []
        self.user_prompts: list[tuple] = []

    async def send_message(self, content: str) -> None:
        self.messages.append(content)

    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        self.widgets.append((html, widget_type, asset))

    async def send_state(self, payload: dict) -> None:
        self.states.append(payload)

    async def send_step_output(self, name: str, output: str) -> None:
        self.steps.append((name, output))

    async def ask_action(self, content: str, actions: list) -> dict | None:
        self.action_prompts.append((content, actions))
        return {"name": "confirm"}

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        self.user_prompts.append((content, timeout))
        return "user response"


@pytest.fixture(autouse=True)
def _reset_store():
    reset_event_store()
    yield
    reset_event_store()


@pytest.fixture()
def store():
    return MemoryEventStore()


@pytest.fixture()
def fake():
    return FakeBus()


@pytest.fixture()
def dual(fake, store, monkeypatch):
    # Patch get_event_store to return our test store
    monkeypatch.setattr("trading_chat.event_store._store", store)
    return DualWriteMessageBus(
        primary=fake,
        context_resolver=lambda: "coin:ETH",
    )


@pytest.mark.asyncio
async def test_send_message_dual_writes(dual, fake, store):
    await dual.send_message("hello world")
    # Primary received the message
    assert fake.messages == ["hello world"]
    # EventStore got the event
    events = await store.get_events("coin:ETH", event_type=EventType.MESSAGE)
    assert len(events) == 1
    assert events[0].payload["content"] == "hello world"


@pytest.mark.asyncio
async def test_send_widget_dual_writes(dual, fake, store):
    await dual.send_widget("<div>chart</div>", "DASHBOARD", "ETH")
    assert len(fake.widgets) == 1
    events = await store.get_events("coin:ETH", event_type=EventType.WIDGET)
    assert len(events) == 1
    assert events[0].payload["widget_type"] == "DASHBOARD"


@pytest.mark.asyncio
async def test_send_state_maps_event_type(dual, fake, store):
    await dual.send_state({"event": "flow_state", "phase": "analysis"})
    assert len(fake.states) == 1
    events = await store.get_events("coin:ETH", event_type=EventType.FLOW_STATE)
    assert len(events) == 1
    assert events[0].payload["phase"] == "analysis"


@pytest.mark.asyncio
async def test_send_state_default_type(dual, fake, store):
    await dual.send_state({"some": "data"})  # no "event" key
    events = await store.get_events("coin:ETH", event_type=EventType.REQUEST_STATE)
    assert len(events) == 1


@pytest.mark.asyncio
async def test_send_step_output(dual, fake, store):
    await dual.send_step_output("Market Mood", "bullish sentiment")
    assert fake.steps == [("Market Mood", "bullish sentiment")]
    events = await store.get_events("coin:ETH", event_type=EventType.STEP_OUTPUT)
    assert len(events) == 1


@pytest.mark.asyncio
async def test_ask_action_records_response(dual, fake, store):
    result = await dual.ask_action("Pick one", [{"name": "confirm", "label": "Yes"}])
    assert result == {"name": "confirm"}
    assert len(fake.action_prompts) == 1
    events = await store.get_events("coin:ETH")
    # action_prompt maps to EventType via payload, but recorded as general
    assert len(events) >= 1


@pytest.mark.asyncio
async def test_ask_user_records(dual, fake, store):
    result = await dual.ask_user("What leverage?", timeout=60)
    assert result == "user response"
    events = await store.get_events("coin:ETH", event_type=EventType.MESSAGE)
    assert len(events) == 1
    assert events[0].payload["direction"] == "ask_user"


@pytest.mark.asyncio
async def test_no_context_still_delivers(fake, store, monkeypatch):
    """When context_resolver returns None, primary still works but no event stored."""
    monkeypatch.setattr("trading_chat.event_store._store", store)
    dual = DualWriteMessageBus(primary=fake, context_resolver=lambda: None)
    await dual.send_message("no context")
    assert fake.messages == ["no context"]
    assert store.event_count == 0


@pytest.mark.asyncio
async def test_context_resolver_exception(fake, store, monkeypatch):
    """If context_resolver raises, primary still works."""
    monkeypatch.setattr("trading_chat.event_store._store", store)

    def bad_resolver():
        raise RuntimeError("session not available")

    dual = DualWriteMessageBus(primary=fake, context_resolver=bad_resolver)
    await dual.send_message("still works")
    assert fake.messages == ["still works"]
    assert store.event_count == 0
