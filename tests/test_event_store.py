"""Tests for trading_chat.event_store — MemoryEventStore."""

from __future__ import annotations

import pytest

from trading_chat.contracts import EventEnvelope, EventType
from trading_chat.event_store import MemoryEventStore, get_event_store, reset_event_store


@pytest.fixture()
def store():
    return MemoryEventStore()


def _make_event(ctx: str = "coin:ETH", etype: EventType = EventType.MESSAGE, **kw) -> EventEnvelope:
    return EventEnvelope(context_id=ctx, event_type=etype, **kw)


@pytest.mark.asyncio
async def test_append_and_get(store):
    e = _make_event(payload={"text": "hello"})
    await store.append(e)
    events = await store.get_events("coin:ETH")
    assert len(events) == 1
    assert events[0].event_id == e.event_id


@pytest.mark.asyncio
async def test_append_idempotent(store):
    e = _make_event(payload={"text": "hello"})
    await store.append(e)
    await store.append(e)  # duplicate
    events = await store.get_events("coin:ETH")
    assert len(events) == 1


@pytest.mark.asyncio
async def test_filter_by_type(store):
    await store.append(_make_event(etype=EventType.MESSAGE, payload={"text": "a"}))
    await store.append(_make_event(etype=EventType.WIDGET, payload={"html": "<div/>"}))
    await store.append(_make_event(etype=EventType.MESSAGE, payload={"text": "b"}))

    msgs = await store.get_events("coin:ETH", event_type=EventType.MESSAGE)
    assert len(msgs) == 2
    widgets = await store.get_events("coin:ETH", event_type=EventType.WIDGET)
    assert len(widgets) == 1


@pytest.mark.asyncio
async def test_filter_after_event_id(store):
    e1 = _make_event(payload={"idx": 1})
    e2 = _make_event(payload={"idx": 2})
    e3 = _make_event(payload={"idx": 3})
    await store.append(e1)
    await store.append(e2)
    await store.append(e3)

    after = await store.get_events("coin:ETH", after_event_id=e1.event_id)
    assert len(after) == 2
    assert after[0].event_id == e2.event_id


@pytest.mark.asyncio
async def test_limit(store):
    for i in range(10):
        await store.append(_make_event(payload={"idx": i}))
    events = await store.get_events("coin:ETH", limit=3)
    assert len(events) == 3


@pytest.mark.asyncio
async def test_get_latest(store):
    await store.append(_make_event(etype=EventType.REQUEST_STATE, payload={"v": 1}))
    await store.append(_make_event(etype=EventType.MESSAGE, payload={"text": "x"}))
    await store.append(_make_event(etype=EventType.REQUEST_STATE, payload={"v": 2}))

    latest = await store.get_latest("coin:ETH", EventType.REQUEST_STATE)
    assert latest is not None
    assert latest.payload["v"] == 2


@pytest.mark.asyncio
async def test_get_latest_none(store):
    result = await store.get_latest("coin:ETH", EventType.WIDGET)
    assert result is None


@pytest.mark.asyncio
async def test_context_isolation(store):
    await store.append(_make_event(ctx="coin:ETH", payload={"a": 1}))
    await store.append(_make_event(ctx="coin:BTC", payload={"b": 2}))

    eth = await store.get_events("coin:ETH")
    btc = await store.get_events("coin:BTC")
    assert len(eth) == 1
    assert len(btc) == 1
    assert eth[0].payload["a"] == 1
    assert btc[0].payload["b"] == 2


@pytest.mark.asyncio
async def test_get_all_context_ids(store):
    await store.append(_make_event(ctx="coin:ETH"))
    await store.append(_make_event(ctx="coin:BTC"))
    await store.append(_make_event(ctx="portfolio:main"))

    ids = await store.get_all_context_ids()
    assert set(ids) == {"coin:ETH", "coin:BTC", "portfolio:main"}


@pytest.mark.asyncio
async def test_clear_context(store):
    await store.append(_make_event(ctx="coin:ETH"))
    await store.append(_make_event(ctx="coin:ETH"))
    await store.append(_make_event(ctx="coin:BTC"))

    removed = await store.clear_context("coin:ETH")
    assert removed == 2
    assert len(await store.get_events("coin:ETH")) == 0
    assert len(await store.get_events("coin:BTC")) == 1


@pytest.mark.asyncio
async def test_event_count(store):
    await store.append(_make_event(ctx="coin:ETH"))
    await store.append(_make_event(ctx="coin:BTC"))
    assert store.event_count == 2


@pytest.mark.asyncio
async def test_trimming(store):
    """Events beyond the cap are trimmed, keeping the newest."""
    import runtime.events.event_store as mod

    original = mod._MAX_EVENTS_PER_CONTEXT
    try:
        mod._MAX_EVENTS_PER_CONTEXT = 5
        s = MemoryEventStore()
        for i in range(10):
            await s.append(_make_event(payload={"idx": i}))
        events = await s.get_events("coin:ETH")
        assert len(events) == 5
        assert events[0].payload["idx"] == 5  # oldest kept
        assert events[-1].payload["idx"] == 9  # newest
    finally:
        mod._MAX_EVENTS_PER_CONTEXT = original


def test_singleton_lifecycle():
    reset_event_store()
    s1 = get_event_store()
    s2 = get_event_store()
    assert s1 is s2
    reset_event_store()
    s3 = get_event_store()
    assert s3 is not s1
    reset_event_store()
