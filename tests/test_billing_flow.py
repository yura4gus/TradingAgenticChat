"""Tests for centralized billing flow helpers."""

from __future__ import annotations

import asyncio
import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("billing flow tests require Python 3.11+", allow_module_level=True)

from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    SubscriptionTier,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


def _profile(credits: int = 10, tier: SubscriptionTier = SubscriptionTier.FREE) -> UserProfile:
    return UserProfile(
        user_id="u-billing",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        credits_balance=credits,
        subscription_tier=tier,
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["1h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical"],
        ),
        widget_config=WidgetConfig(),
    )


@pytest.fixture()
def billing_module():
    store: dict = {}
    cl = MagicMock()
    cl.user_session = MagicMock()
    cl.user_session.get = MagicMock(side_effect=lambda key, default=None: store.get(key, default))
    cl.user_session.set = MagicMock(side_effect=lambda key, value: store.__setitem__(key, value))

    def _message_factory(content: str = "", actions=None):
        msg = MagicMock()
        msg.content = content
        msg.actions = actions or []
        msg.send = AsyncMock()
        return msg

    cl.Message = _message_factory

    # Keep chainlit mock in sys.modules for the test's lifetime
    # (session_adapter does lazy imports at call time, not import time)
    prev_cl = sys.modules.get("chainlit")
    sys.modules["chainlit"] = cl
    sys.modules.pop("chat.billing", None)
    sys.modules.pop("chat.session_adapter", None)
    sys.modules.pop("chat.message_bus", None)
    mod = importlib.import_module("chat.billing")

    mod.update_profile = AsyncMock(side_effect=lambda p: store.__setitem__("profile", p))
    mod._emit_credits_state = AsyncMock()
    mod._persist_ledger = AsyncMock()
    mod.send_billing_ledger_state = AsyncMock()

    yield mod, store

    # Cleanup
    sys.modules.pop("chat.billing", None)
    sys.modules.pop("chat.session_adapter", None)
    sys.modules.pop("chat.message_bus", None)
    if prev_cl is not None:
        sys.modules["chainlit"] = prev_cl
    else:
        sys.modules.pop("chainlit", None)


def test_charge_task_is_idempotent(billing_module):
    billing, store = billing_module
    profile = _profile(credits=10)
    store["profile"] = profile

    async def _run():
        first = await billing.charge_task(
            profile,
            "analyze",
            source="test",
            request_id="r1",
            idempotency_key="same-key",
        )
        second = await billing.charge_task(
            first,
            "analyze",
            source="test",
            request_id="r1",
            idempotency_key="same-key",
        )
        return first, second

    first, second = asyncio.run(_run())

    assert first.credits_balance == 5
    assert second.credits_balance == 5
    assert len(store.get("credit_ledger", [])) == 1


def test_run_billed_denies_when_no_credits(billing_module):
    billing, _store = billing_module
    profile = _profile(credits=0)
    op = AsyncMock()

    async def _run():
        return await billing.run_billed(
            profile,
            "analyze",
            source="test",
            operation=op,
        )

    result = asyncio.run(_run())

    assert result is None
    op.assert_not_awaited()


def test_run_billed_executes_and_charges(billing_module):
    billing, _store = billing_module
    profile = _profile(credits=10)
    op = AsyncMock()

    async def _run():
        return await billing.run_billed(
            profile,
            "trade_plan",
            source="test",
            operation=op,
        )

    updated = asyncio.run(_run())

    op.assert_awaited_once()
    assert updated is not None
    assert updated.credits_balance == 5


def test_concurrent_charge_same_key_only_once(billing_module):
    billing, store = billing_module
    profile = _profile(credits=10)

    async def _run():
        return await asyncio.gather(
            billing.charge_task(
                profile,
                "analyze",
                source="test",
                request_id="race-1",
                idempotency_key="race-key",
            ),
            billing.charge_task(
                profile,
                "analyze",
                source="test",
                request_id="race-1",
                idempotency_key="race-key",
            ),
        )

    first, second = asyncio.run(_run())

    assert first.credits_balance == 5
    assert second.credits_balance in (10, 5)
    assert len(store.get("credit_ledger", [])) == 1
