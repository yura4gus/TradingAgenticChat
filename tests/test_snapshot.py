"""Tests for one-shot context snapshot building."""

import pytest

from context.snapshot import ContextSnapshot, build_snapshot, _derive_risk_flags


@pytest.mark.asyncio
async def test_build_snapshot_eth():
    snapshot = await build_snapshot("ETH", "test-user", ["1h", "4h"])

    assert snapshot.asset == "ETH"
    assert snapshot.technical["price"] == 3250.0
    assert len(snapshot.technical["support_levels"]) > 0
    assert snapshot.onchain["smart_money_sentiment"] == "accumulating"
    assert len(snapshot.news) > 0
    assert snapshot.portfolio["total_value_usd"] == 10000.0
    assert snapshot.snapshot_id != ""


@pytest.mark.asyncio
async def test_build_snapshot_unknown_asset():
    snapshot = await build_snapshot("UNKNOWN", "test-user")

    assert snapshot.asset == "UNKNOWN"
    assert snapshot.technical["price"] == 100.0  # default


def test_risk_flags_overbought():
    flags = _derive_risk_flags(
        {"indicators": {"RSI_14": 85, "volume_change_pct": 10}},
        {"whale_transactions_24h": 5},
        {"available_risk_pct": 10},
    )
    assert any("overbought" in f for f in flags)


def test_risk_flags_oversold():
    flags = _derive_risk_flags(
        {"indicators": {"RSI_14": 15, "volume_change_pct": 10}},
        {"whale_transactions_24h": 5},
        {"available_risk_pct": 10},
    )
    assert any("oversold" in f for f in flags)


def test_risk_flags_low_risk_budget():
    flags = _derive_risk_flags(
        {"indicators": {}},
        {"whale_transactions_24h": 5},
        {"available_risk_pct": 1.5},
    )
    assert any("risk budget" in f for f in flags)


def test_risk_flags_whale_activity():
    flags = _derive_risk_flags(
        {"indicators": {}},
        {"whale_transactions_24h": 60},
        {"available_risk_pct": 10},
    )
    assert any("whale" in f.lower() for f in flags)
