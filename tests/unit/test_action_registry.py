"""Tests for DirectActionRegistry dispatch and handler lookup."""

from __future__ import annotations

import asyncio

import pytest

from chat.action_registry import DirectActionRegistry


def test_register_and_dispatch():
    reg = DirectActionRegistry()
    called_with = {}

    @reg.register("test_action")
    async def handler(action):
        called_with["name"] = action.name
        called_with["payload"] = action.payload

    asyncio.run(reg.dispatch("test_action", {"key": "val"}))
    assert called_with["name"] == "test_action"
    assert called_with["payload"] == {"key": "val"}


def test_dispatch_unknown_raises():
    reg = DirectActionRegistry()
    with pytest.raises(KeyError, match="No action handler"):
        asyncio.run(reg.dispatch("missing", {}))


def test_get_handler_returns_none_for_unknown():
    reg = DirectActionRegistry()
    assert reg.get_handler("missing") is None


def test_get_handler_returns_registered():
    reg = DirectActionRegistry()

    @reg.register("my_action")
    async def handler(action):
        pass

    assert reg.get_handler("my_action") is handler
