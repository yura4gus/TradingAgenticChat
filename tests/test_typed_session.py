"""Tests for chat.typed_session — typed property accessors over session dict."""

from __future__ import annotations

import pytest

from runtime.session.adapter import bind_sid, session, unbind_sid
from runtime.session.bindings import TypedSession, typed_session


@pytest.fixture(autouse=True)
def _session_setup():
    """Bind a test sid and clean up after each test."""
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("ts-test-sid")
    bind_sid("ts-test-sid")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("ts-test-sid")


def test_singleton_is_typed_session():
    assert isinstance(typed_session, TypedSession)


def test_profile_roundtrip():
    assert typed_session.profile is None
    sentinel = object()
    session.set("profile", sentinel)
    assert typed_session.profile is sentinel


def test_profile_setter():
    sentinel = object()
    typed_session.profile = sentinel
    assert session.get("profile") is sentinel


def test_asset_roundtrip():
    assert typed_session.asset is None
    sentinel = object()
    typed_session.asset = sentinel
    assert session.get("asset") is sentinel
    assert typed_session.asset is sentinel


def test_trade_setups_default_empty_dict():
    assert typed_session.trade_setups == {}


def test_trade_setups_setter():
    typed_session.trade_setups = {"setup-1": {"status": "active"}}
    assert session.get("trade_setups") == {"setup-1": {"status": "active"}}


def test_positions_default_empty_dict():
    assert typed_session.positions == {}


def test_flow_state_default_empty_dict():
    assert typed_session.flow_state == {}


def test_trace_id_default():
    assert typed_session.trace_id == "-"


def test_trace_id_setter():
    typed_session.trace_id = "abc123"
    assert session.get("trace_id") == "abc123"
    assert typed_session.trace_id == "abc123"


def test_chat_mode_default():
    assert typed_session.chat_mode == "welcome"


def test_chat_mode_setter():
    typed_session.chat_mode = "chat"
    assert typed_session.chat_mode == "chat"


def test_user_env_default():
    assert typed_session.user_env == {}


def test_credit_ledger_default():
    assert typed_session.credit_ledger == []


def test_billing_charge_keys_default():
    assert typed_session.billing_charge_keys == []


def test_request_asset_map_default():
    assert typed_session.request_asset_map == {}


def test_request_asset_map_setter():
    typed_session.request_asset_map = {"req-1": "BTC"}
    assert typed_session.request_asset_map == {"req-1": "BTC"}


def test_coin_sessions_default():
    assert typed_session.coin_sessions == {}


def test_interop_with_raw_session():
    """Typed and raw access share the same backing store."""
    session.set("chat_mode", "analysis")
    assert typed_session.chat_mode == "analysis"

    typed_session.chat_mode = "welcome"
    assert session.get("chat_mode") == "welcome"
