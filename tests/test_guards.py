"""Tests for trading_chat.guards — runtime invariant enforcement."""

from __future__ import annotations

import pytest

from trading_chat.guards import (
    ContextBindingViolation,
    Guards,
    TerminalStateViolation,
)


@pytest.fixture()
def guards():
    return Guards()


# --- Immutable binding ---


def test_bind_request_first_time(guards):
    guards.bind_request("r-1", "coin:ETH")
    assert guards.get_binding("r-1") == "coin:ETH"


def test_bind_request_same_context_ok(guards):
    guards.bind_request("r-1", "coin:ETH")
    guards.bind_request("r-1", "coin:ETH")  # same — no error
    assert guards.get_binding("r-1") == "coin:ETH"


def test_bind_request_different_context_raises(guards):
    guards.bind_request("r-1", "coin:ETH")
    with pytest.raises(ContextBindingViolation, match="already bound"):
        guards.bind_request("r-1", "coin:BTC")


def test_get_binding_unknown(guards):
    assert guards.get_binding("r-999") is None


# --- Terminal exactly-once ---


def test_mark_terminal_first_time(guards):
    guards.mark_terminal("r-1", "done")
    assert guards.is_terminal("r-1")
    assert guards.get_terminal_status("r-1").value == "done"


def test_mark_terminal_twice_raises(guards):
    guards.mark_terminal("r-1", "done")
    with pytest.raises(TerminalStateViolation, match="already terminal"):
        guards.mark_terminal("r-1", "failed")


def test_mark_terminal_same_status_still_raises(guards):
    guards.mark_terminal("r-1", "cancelled")
    with pytest.raises(TerminalStateViolation):
        guards.mark_terminal("r-1", "cancelled")


def test_is_terminal_false_for_unknown(guards):
    assert not guards.is_terminal("r-999")
    assert guards.get_terminal_status("r-999") is None


def test_all_terminal_statuses(guards):
    for i, status in enumerate(["done", "failed", "cancelled", "stopped"]):
        guards.mark_terminal(f"r-{i}", status)
        assert guards.get_terminal_status(f"r-{i}").value == status


# --- Idempotency ---


def test_idempotency_first_call_returns_true(guards):
    assert guards.check_idempotency("key-1") is True


def test_idempotency_second_call_returns_false(guards):
    guards.check_idempotency("key-1")
    assert guards.check_idempotency("key-1") is False


def test_idempotency_different_keys(guards):
    assert guards.check_idempotency("key-1") is True
    assert guards.check_idempotency("key-2") is True
    assert guards.check_idempotency("key-1") is False


# --- Cleanup ---


def test_clear_request(guards):
    guards.bind_request("r-1", "coin:ETH")
    guards.mark_terminal("r-1", "done")
    guards.clear_request("r-1")
    assert guards.get_binding("r-1") is None
    assert not guards.is_terminal("r-1")


def test_clear_all(guards):
    guards.bind_request("r-1", "coin:ETH")
    guards.mark_terminal("r-2", "failed")
    guards.check_idempotency("key-1")
    guards.clear_all()
    assert guards.binding_count == 0
    assert guards.terminal_count == 0
    assert guards.check_idempotency("key-1") is True  # reset


# --- Introspection ---


def test_counts(guards):
    guards.bind_request("r-1", "coin:ETH")
    guards.bind_request("r-2", "coin:BTC")
    guards.mark_terminal("r-3", "done")
    assert guards.binding_count == 2
    assert guards.terminal_count == 1
