"""Tests for trading_chat.read_models — materialized views."""

from __future__ import annotations

import pytest

from trading_chat.contracts import EventEnvelope, EventType
from trading_chat.event_store import MemoryEventStore
from trading_chat.read_models import ContextReadModel, ReadModelStore


@pytest.fixture()
def store():
    return MemoryEventStore()


@pytest.fixture()
def rm(store):
    return ReadModelStore(store)


def _ev(ctx: str, etype: EventType, payload: dict | None = None, **kw) -> EventEnvelope:
    return EventEnvelope(context_id=ctx, event_type=etype, payload=payload or {}, **kw)


# --- ContextReadModel ---


def test_apply_state_events():
    model = ContextReadModel(context_id="coin:ETH")
    model.apply_event(_ev("coin:ETH", EventType.REQUEST_STATE, {"status": "in_progress"}))
    model.apply_event(_ev("coin:ETH", EventType.FLOW_STATE, {"phase": "analysis"}))

    assert model.request_state == {"status": "in_progress"}
    assert model.flow_state == {"phase": "analysis"}
    assert model.event_count == 2


def test_apply_message_appends():
    model = ContextReadModel(context_id="coin:ETH")
    model.apply_event(_ev("coin:ETH", EventType.MESSAGE, {"content": "hello"}))
    model.apply_event(_ev("coin:ETH", EventType.MESSAGE, {"content": "world"}))

    assert len(model.messages) == 2
    assert model.messages[0]["content"] == "hello"


def test_apply_widget_appends():
    model = ContextReadModel(context_id="coin:ETH")
    model.apply_event(_ev("coin:ETH", EventType.WIDGET, {"html": "<div/>"}))
    assert len(model.widgets) == 1


def test_last_writer_wins_for_states():
    model = ContextReadModel(context_id="coin:ETH")
    model.apply_event(_ev("coin:ETH", EventType.CREDITS_STATE, {"balance": 100}))
    model.apply_event(_ev("coin:ETH", EventType.CREDITS_STATE, {"balance": 90}))
    assert model.credits_state == {"balance": 90}


def test_to_dict():
    model = ContextReadModel(context_id="coin:ETH")
    model.apply_event(_ev("coin:ETH", EventType.ASSET_STATE, {"symbol": "ETH"}))
    d = model.to_dict()
    assert d["context_id"] == "coin:ETH"
    assert d["asset_state"] == {"symbol": "ETH"}
    assert d["event_count"] == 1


# --- ReadModelStore ---


@pytest.mark.asyncio
async def test_apply_event_creates_model(rm):
    rm.apply_event(_ev("coin:ETH", EventType.MESSAGE, {"content": "hi"}))
    snap = rm.get_snapshot("coin:ETH")
    assert snap is not None
    assert len(snap.messages) == 1


@pytest.mark.asyncio
async def test_rebuild_from_store(store, rm):
    await store.append(_ev("coin:ETH", EventType.REQUEST_STATE, {"v": 1}))
    await store.append(_ev("coin:ETH", EventType.REQUEST_STATE, {"v": 2}))
    await store.append(_ev("coin:ETH", EventType.MESSAGE, {"text": "hi"}))

    model = await rm.rebuild("coin:ETH")
    assert model.request_state == {"v": 2}
    assert len(model.messages) == 1
    assert model.event_count == 3


@pytest.mark.asyncio
async def test_rebuild_all(store, rm):
    await store.append(_ev("coin:ETH", EventType.MESSAGE, {"text": "a"}))
    await store.append(_ev("coin:BTC", EventType.MESSAGE, {"text": "b"}))

    count = await rm.rebuild_all()
    assert count == 2
    assert rm.get_snapshot("coin:ETH") is not None
    assert rm.get_snapshot("coin:BTC") is not None


@pytest.mark.asyncio
async def test_get_or_create(rm):
    model = rm.get_or_create("coin:SOL")
    assert model.context_id == "coin:SOL"
    assert model.event_count == 0
    # Same instance on second call
    assert rm.get_or_create("coin:SOL") is model


def test_clear(rm):
    rm.apply_event(_ev("coin:ETH", EventType.MESSAGE, {"text": "hi"}))
    rm.clear("coin:ETH")
    assert rm.get_snapshot("coin:ETH") is None


def test_clear_all(rm):
    rm.apply_event(_ev("coin:ETH", EventType.MESSAGE))
    rm.apply_event(_ev("coin:BTC", EventType.MESSAGE))
    rm.clear_all()
    assert rm.context_count == 0
