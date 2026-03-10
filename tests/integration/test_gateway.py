"""Tests for trading_chat.gateway — FastAPI v2 API endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from runtime.events.event_store import MemoryEventStore
from runtime.events.gateway import create_gateway_app
from runtime.guards import Guards
from runtime.events.read_models import ReadModelStore


@pytest.fixture()
def deps():
    store = MemoryEventStore()
    guards = Guards()
    rm = ReadModelStore(store)
    return store, guards, rm


@pytest.fixture()
def client(deps):
    store, guards, rm = deps
    app = create_gateway_app(event_store=store, guards=guards, read_models=rm)
    return TestClient(app)


# --- Health ---


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "event_count" in data


# --- Commands ---


def test_post_command(client):
    resp = client.post(
        "/commands",
        json={
            "context_id": "coin:ETH",
            "command_type": "message",
            "payload": {"text": "analyze ETH"},
            "idempotency_key": "cmd-1",
        },
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "accepted"
    assert "event_id" in data


def test_post_command_duplicate(client):
    body = {
        "context_id": "coin:ETH",
        "command_type": "message",
        "payload": {"text": "analyze ETH"},
        "idempotency_key": "cmd-dup",
    }
    client.post("/commands", json=body)
    resp = client.post("/commands", json=body)
    assert resp.status_code == 202
    assert resp.json()["status"] == "duplicate"


# --- Actions ---


def test_post_action(client):
    resp = client.post(
        "/actions",
        json={
            "context_id": "coin:ETH",
            "command_type": "action",
            "payload": {"action_name": "confirm", "request_id": "r-1"},
            "idempotency_key": "act-1",
        },
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "accepted"


def test_post_action_binding_conflict(client, deps):
    store, guards, rm = deps
    # Pre-bind r-1 to coin:ETH
    guards.bind_request("r-1", "coin:ETH")

    resp = client.post(
        "/actions",
        json={
            "context_id": "coin:BTC",
            "command_type": "action",
            "payload": {"request_id": "r-1"},
            "idempotency_key": "act-conflict",
        },
    )
    assert resp.status_code == 409
    assert "already bound" in resp.json()["detail"]


# --- Cancel ---


def test_post_cancel(client):
    resp = client.post(
        "/cancel",
        json={
            "context_id": "coin:ETH",
            "command_type": "cancel",
            "payload": {"request_id": "r-cancel-1"},
            "idempotency_key": "can-1",
        },
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "cancelled"


def test_post_cancel_missing_request_id(client):
    resp = client.post(
        "/cancel",
        json={
            "context_id": "coin:ETH",
            "command_type": "cancel",
            "payload": {},
            "idempotency_key": "can-bad",
        },
    )
    assert resp.status_code == 400
    assert "request_id required" in resp.json()["detail"]


def test_post_cancel_already_terminal(client, deps):
    store, guards, rm = deps
    guards.mark_terminal("r-done", "done")

    resp = client.post(
        "/cancel",
        json={
            "context_id": "coin:ETH",
            "command_type": "cancel",
            "payload": {"request_id": "r-done"},
            "idempotency_key": "can-term",
        },
    )
    assert resp.status_code == 409
    assert "already terminal" in resp.json()["detail"]


# --- Events ---


def test_get_events_empty(client):
    resp = client.get("/contexts/coin:ETH/events")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 0
    assert data["events"] == []


def test_get_events_after_command(client):
    client.post(
        "/commands",
        json={
            "context_id": "coin:ETH",
            "command_type": "message",
            "payload": {"text": "hi"},
            "idempotency_key": "ev-1",
        },
    )
    resp = client.get("/contexts/coin:ETH/events")
    data = resp.json()
    assert data["count"] == 1


def test_get_events_with_type_filter(client):
    client.post(
        "/commands",
        json={
            "context_id": "coin:ETH",
            "command_type": "message",
            "payload": {"text": "hi"},
            "idempotency_key": "f-1",
        },
    )
    resp = client.get("/contexts/coin:ETH/events?event_type=widget")
    assert resp.json()["count"] == 0


# --- State ---


def test_get_state_empty(client):
    resp = client.get("/contexts/coin:ETH/state")
    assert resp.status_code == 200
    data = resp.json()
    assert data["context_id"] == "coin:ETH"
    assert data["event_count"] == 0


def test_get_state_after_events(client):
    client.post(
        "/commands",
        json={
            "context_id": "coin:ETH",
            "command_type": "message",
            "payload": {"text": "hello"},
            "idempotency_key": "st-1",
        },
    )
    resp = client.get("/contexts/coin:ETH/state")
    data = resp.json()
    assert data["event_count"] >= 1
