"""Tests for context/providers/ — all data provider stubs."""

from __future__ import annotations

from context.providers.execution import fetch_execution_state
from context.providers.news import fetch_news
from context.providers.onchain import fetch_onchain
from context.providers.portfolio import fetch_portfolio
from context.providers.technical import fetch_technical

# ── Technical provider ────────────────────────────────────────────────


class TestTechnicalProvider:
    async def test_known_asset_returns_data(self):
        data = await fetch_technical("BTC", ["4h", "1d"])
        assert data["price"] == 68000.0
        assert len(data["support_levels"]) >= 2
        assert len(data["resistance_levels"]) >= 2
        assert "RSI_14" in data["indicators"]
        assert data["timeframes_analyzed"] == ["4h", "1d"]

    async def test_case_insensitive(self):
        data = await fetch_technical("btc", ["1h"])
        assert data["price"] == 68000.0

    async def test_eth_data(self):
        data = await fetch_technical("ETH", ["4h"])
        assert data["price"] == 3250.0
        assert data["trend"] == "uptrend"

    async def test_sol_data(self):
        data = await fetch_technical("SOL", ["4h"])
        assert data["price"] == 142.0

    async def test_unknown_asset_returns_default(self):
        data = await fetch_technical("UNKNOWN_TOKEN", ["1d"])
        assert data["price"] == 100.0
        assert data["trend"] == "neutral"
        assert data["timeframes_analyzed"] == ["1d"]

    async def test_returns_copy(self):
        """Ensure demo data is not mutated between calls."""
        data1 = await fetch_technical("BTC", ["4h"])
        data1["price"] = 999999.0
        data2 = await fetch_technical("BTC", ["4h"])
        assert data2["price"] == 68000.0


# ── Onchain provider ─────────────────────────────────────────────────


class TestOnchainProvider:
    async def test_known_asset_returns_data(self):
        data = await fetch_onchain("BTC")
        assert data["net_flow_exchanges_24h"] == -45000.0
        assert data["whale_transactions_24h"] == 85
        assert data["smart_money_sentiment"] == "accumulating"

    async def test_case_insensitive(self):
        data = await fetch_onchain("eth")
        assert data["dex_volume_24h"] == 2_800_000_000

    async def test_unknown_asset_returns_default(self):
        data = await fetch_onchain("UNKNOWN_TOKEN")
        assert data["net_flow_exchanges_24h"] == 0.0
        assert data["smart_money_sentiment"] == "unknown"

    async def test_returns_copy(self):
        data1 = await fetch_onchain("ETH")
        data1["whale_transactions_24h"] = 999
        data2 = await fetch_onchain("ETH")
        assert data2["whale_transactions_24h"] == 28


# ── News provider ─────────────────────────────────────────────────────


class TestNewsProvider:
    async def test_known_asset_returns_list(self):
        data = await fetch_news("BTC")
        assert isinstance(data, list)
        assert len(data) >= 2
        assert data[0]["sentiment"] in ("bullish", "bearish", "neutral")
        assert "title" in data[0]
        assert "source" in data[0]

    async def test_case_insensitive(self):
        data = await fetch_news("eth")
        assert len(data) >= 2

    async def test_unknown_asset_returns_empty(self):
        data = await fetch_news("UNKNOWN_TOKEN")
        assert data == []

    async def test_returns_copy(self):
        data1 = await fetch_news("BTC")
        data1.clear()
        data2 = await fetch_news("BTC")
        assert len(data2) >= 2


# ── Portfolio provider ────────────────────────────────────────────────


class TestPortfolioProvider:
    async def test_returns_portfolio_data(self):
        data = await fetch_portfolio("user-1")
        assert data["total_value_usd"] == 10_000.0
        assert data["available_balance_usd"] == 6_500.0
        assert data["open_positions"] == 2
        assert "available_risk_pct" in data
        assert "daily_pnl_usd" in data

    async def test_different_user_same_data(self):
        """Stub returns the same data for all users."""
        data1 = await fetch_portfolio("user-1")
        data2 = await fetch_portfolio("user-2")
        assert data1["total_value_usd"] == data2["total_value_usd"]


# ── Execution state provider ─────────────────────────────────────────


class TestExecutionStateProvider:
    async def test_returns_execution_state(self):
        data = await fetch_execution_state("user-1", "ETH")
        assert isinstance(data["active_orders"], list)
        assert isinstance(data["pending_orders"], list)
        assert isinstance(data["recent_fills"], list)
        assert data["has_open_position"] is False

    async def test_different_assets_same_data(self):
        """Stub returns the same data for all assets."""
        data1 = await fetch_execution_state("user-1", "ETH")
        data2 = await fetch_execution_state("user-1", "BTC")
        assert data1 == data2
