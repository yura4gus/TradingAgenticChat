"""Tests for Phase 4 modules: feature flags, task queue, http pool, Jinja2 templates."""

from __future__ import annotations

import asyncio
import os
from unittest.mock import AsyncMock, patch

import pytest


# ---------------------------------------------------------------------------
# Feature flags
# ---------------------------------------------------------------------------

class TestFeatureFlags:
    def test_default_flags(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        assert ff.is_enabled("live_execution") is False
        assert ff.is_enabled("process_flow_v2") is True
        assert ff.is_enabled("unknown_flag") is False

    def test_env_override(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        with patch.dict(os.environ, {"FF_LIVE_EXECUTION": "true"}):
            assert ff.is_enabled("live_execution") is True
        with patch.dict(os.environ, {"FF_LIVE_EXECUTION": "0"}):
            assert ff.is_enabled("live_execution") is False

    def test_local_override(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        ff.override("live_execution", True)
        assert ff.is_enabled("live_execution") is True
        ff.clear_overrides()
        assert ff.is_enabled("live_execution") is False

    def test_all_flags(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        all_flags = ff.all_flags()
        assert isinstance(all_flags, dict)
        assert "live_execution" in all_flags
        assert "process_flow_v2" in all_flags

    async def test_async_enabled(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        result = await ff.is_enabled_async("process_flow_v2")
        assert result is True

    async def test_async_redis_lookup(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        mock_redis = AsyncMock()
        mock_redis.get.return_value = "1"
        ff.attach_redis(mock_redis)

        result = await ff.is_enabled_async("live_execution")
        assert result is True
        mock_redis.get.assert_called_once_with("ff:live_execution")

    async def test_set_flag_redis(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        mock_redis = AsyncMock()
        ff.attach_redis(mock_redis)
        await ff.set_flag("whale_alerts", True)
        mock_redis.set.assert_called_once_with("ff:whale_alerts", "1")

    async def test_set_flag_local(self):
        from chat.feature_flags import FeatureFlags

        ff = FeatureFlags()
        await ff.set_flag("whale_alerts", True)
        assert ff.is_enabled("whale_alerts") is True

    def test_module_singleton(self):
        from chat.feature_flags import flags

        assert flags is not None
        assert isinstance(flags.all_flags(), dict)


# ---------------------------------------------------------------------------
# Task queue
# ---------------------------------------------------------------------------

class TestTaskQueue:
    async def test_submit_returns_result(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def dummy():
            return 42
        result = await q.submit("default", dummy())
        assert result == 42

    async def test_submit_llm_queue(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def dummy():
            return "llm_result"
        result = await q.submit("llm", dummy())
        assert result == "llm_result"

    async def test_submit_propagates_exception(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def failing():
            raise ValueError("test error")
        with pytest.raises(ValueError, match="test error"):
            await q.submit("default", failing())

    async def test_stats_tracking(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def dummy():
            return 1
        await q.submit("llm", dummy())
        stats = q.get_stats()
        assert stats["llm"]["submitted"] == 1
        assert stats["llm"]["completed"] == 1
        assert stats["llm"]["failed"] == 0

    async def test_failed_stats(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def failing():
            raise RuntimeError("boom")
        try:
            await q.submit("execution", failing())
        except RuntimeError:
            pass
        stats = q.get_stats()
        assert stats["execution"]["failed"] == 1

    async def test_unknown_queue_uses_default(self):
        from chat.task_queue import TaskQueue

        q = TaskQueue()
        async def dummy():
            return "ok"
        result = await q.submit("nonexistent", dummy())
        assert result == "ok"
        stats = q.get_stats()
        assert stats["default"]["submitted"] == 1

    def test_module_singleton(self):
        from chat.task_queue import task_queue

        assert task_queue is not None


# ---------------------------------------------------------------------------
# HTTP pool
# ---------------------------------------------------------------------------

class TestHttpPool:
    def test_get_client_returns_client(self):
        from mcp_bus.http_pool import get_client

        client = get_client()
        assert client is not None
        assert not client.is_closed

    def test_get_client_singleton(self):
        from mcp_bus.http_pool import get_client

        c1 = get_client()
        c2 = get_client()
        assert c1 is c2

    async def test_close_pool(self):
        from mcp_bus import http_pool

        # Get a client first
        client = http_pool.get_client()
        assert not client.is_closed

        await http_pool.close_pool()
        assert http_pool._client is None

        # Getting a new client should create a fresh one
        new_client = http_pool.get_client()
        assert new_client is not client


# ---------------------------------------------------------------------------
# Jinja2 templates
# ---------------------------------------------------------------------------

class TestJinja2Templates:
    def test_env_creation(self):
        from widgets.templates import get_env

        env = get_env()
        assert env is not None
        assert "format_usd" in env.filters
        assert "format_pct" in env.filters

    def test_format_usd_filter(self):
        from widgets.templates import _format_usd

        assert _format_usd(1234.56, compact=False) == "$1,234.56"
        assert _format_usd(1_500_000) == "$1.5M"
        assert _format_usd(2_000_000_000) == "$2.0B"
        assert _format_usd(5000) == "$5K"

    def test_format_pct_filter(self):
        from widgets.templates import _format_pct

        assert _format_pct(5.23) == "+5.2%"
        assert _format_pct(-3.1) == "-3.1%"
        assert _format_pct(0.0) == "0.0%"

    def test_signal_color_filter(self):
        from widgets.templates import _signal_color

        assert "buy" in _signal_color("bullish")
        assert "sell" in _signal_color("bearish")
        assert "muted" in _signal_color("neutral")

    def test_render_template(self):
        from widgets.templates import render_template

        # Render widget_card directly
        html = render_template(
            "widget_card.html.j2",
            widget_type="TEST",
            header={
                "icon": "X",
                "title": "Test Widget",
                "asset": "BTC",
                "badge": "+5%",
                "badge_variant": "buy",
                "subtitle": "",
            },
            body="<p>Test body</p>",
            asset="BTC",
            data_source="test",
            include_styles=False,
            styles_css="",
        )
        assert "rx-widget--test" in html
        assert "Test Widget" in html
        assert "Test body" in html

    def test_quick_stats_jinja2(self):
        from models.widgets import CardMeta, QuickStatsCard
        from widgets.html.quick_stats import render_quick_stats_jinja2

        card = QuickStatsCard(
            card_type="QUICK_STATS",
            asset="BTC",
            price=65000.0,
            change_24h_pct=2.5,
            volume_24h=30_000_000_000,
            market_cap=1_200_000_000_000,
            ath=69000.0,
            ath_change_pct=-5.8,
            rank=1,
            circulating_supply=19_500_000,
            fdv=1_350_000_000_000,
            meta=CardMeta(source_count=1, updated_ago="just now", confidence=90, data_source="test"),
        )
        html = render_quick_stats_jinja2(card, include_styles=False)
        assert "QUICK_STATS" in html
        assert "BTC" in html
        assert "$65,000.00" in html
