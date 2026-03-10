"""Tests for RequestLifecycle state machine (Phase 6).

Covers:
- State machine creation and valid transitions
- Invalid transition rejection
- Terminal state enforcement
- Serialization roundtrip
- Stage accumulation
"""

import pytest

from chat.request_lifecycle import (
    LifecycleStatus,
    RequestLifecycle,
    TERMINAL_STATUSES,
)


class TestLifecycleCreation:
    def test_create_starts_accepted(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        assert lc.status == LifecycleStatus.ACCEPTED
        assert lc.request_id == "req-001"
        assert lc.request_kind == "dashboard"
        assert lc.asset_symbol == "BTC"
        assert lc.progress == 0
        assert lc.stages == ()
        assert lc.created_at
        assert lc.updated_at

    def test_create_with_mode(self):
        lc = RequestLifecycle.create("req-001", "analyze", "ETH", mode="expanded")
        assert lc.mode == "expanded"


class TestValidTransitions:
    def test_accepted_to_in_progress(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc2 = lc.transition("in_progress", stage="Collecting", progress=10)
        assert lc2.status == LifecycleStatus.IN_PROGRESS
        assert lc2.progress == 10
        assert lc2.current_stage == "Collecting"
        assert "Collecting" in lc2.stages

    def test_in_progress_to_in_progress(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="Collecting", progress=10)
        lc = lc.transition("in_progress", stage="Building", progress=50)
        assert lc.status == LifecycleStatus.IN_PROGRESS
        assert lc.progress == 50
        assert lc.stages == ("Collecting", "Building")

    def test_in_progress_to_done(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="Collecting", progress=10)
        lc = lc.transition("done", stage="Ready", progress=100)
        assert lc.status == LifecycleStatus.DONE
        assert lc.is_terminal is True

    def test_in_progress_to_stopped(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="Collecting", progress=10)
        lc = lc.transition("stopped")
        assert lc.status == LifecycleStatus.STOPPED
        assert lc.is_terminal is True

    def test_in_progress_to_failed(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress")
        lc = lc.transition("failed")
        assert lc.status == LifecycleStatus.FAILED
        assert lc.is_terminal is True

    def test_accepted_to_stopped(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("stopped")
        assert lc.status == LifecycleStatus.STOPPED

    def test_accepted_to_failed(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("failed")
        assert lc.status == LifecycleStatus.FAILED


class TestInvalidTransitions:
    def test_done_to_in_progress_rejected(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", progress=50)
        lc = lc.transition("done", progress=100)
        lc2 = lc.transition("in_progress", progress=50)
        # Should return same object, no transition
        assert lc2.status == LifecycleStatus.DONE
        assert lc2.progress == 100

    def test_stopped_to_done_rejected(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress")
        lc = lc.transition("stopped")
        lc2 = lc.transition("done")
        assert lc2.status == LifecycleStatus.STOPPED

    def test_accepted_to_done_rejected(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc2 = lc.transition("done")
        # accepted → done is not allowed (must go through in_progress)
        assert lc2.status == LifecycleStatus.ACCEPTED

    def test_invalid_status_string_rejected(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc2 = lc.transition("nonexistent")
        assert lc2.status == LifecycleStatus.ACCEPTED


class TestImmutability:
    def test_transition_returns_new_instance(self):
        lc1 = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc2 = lc1.transition("in_progress", stage="S1")
        assert lc1 is not lc2
        assert lc1.status == LifecycleStatus.ACCEPTED
        assert lc2.status == LifecycleStatus.IN_PROGRESS


class TestStageAccumulation:
    def test_stages_accumulate_in_order(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="A", progress=10)
        lc = lc.transition("in_progress", stage="B", progress=50)
        lc = lc.transition("in_progress", stage="C", progress=80)
        assert lc.stages == ("A", "B", "C")
        assert lc.current_stage == "C"

    def test_duplicate_stages_not_added(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="A", progress=10)
        lc = lc.transition("in_progress", stage="A", progress=20)
        assert lc.stages == ("A",)


class TestSerialization:
    def test_roundtrip(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", stage="Collecting", progress=50)
        data = lc.to_dict()
        restored = RequestLifecycle.from_dict(data)
        assert restored.request_id == lc.request_id
        assert restored.request_kind == lc.request_kind
        assert restored.asset_symbol == lc.asset_symbol
        assert restored.status == lc.status
        assert restored.progress == lc.progress
        assert restored.stages == lc.stages
        assert restored.mode == lc.mode

    def test_to_dict_format(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC", mode="expanded")
        lc = lc.transition("in_progress", stage="S1", progress=10)
        d = lc.to_dict()
        assert d["requestId"] == "req-001"
        assert d["requestKind"] == "dashboard"
        assert d["assetSymbol"] == "BTC"
        assert d["status"] == "in_progress"
        assert d["progress"] == 10
        assert d["stages"] == ["S1"]
        assert d["mode"] == "expanded"


class TestTerminalStatuses:
    def test_terminal_set(self):
        assert LifecycleStatus.DONE in TERMINAL_STATUSES
        assert LifecycleStatus.STOPPED in TERMINAL_STATUSES
        assert LifecycleStatus.FAILED in TERMINAL_STATUSES
        assert LifecycleStatus.IN_PROGRESS not in TERMINAL_STATUSES
        assert LifecycleStatus.ACCEPTED not in TERMINAL_STATUSES

    def test_is_terminal_property(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        assert lc.is_terminal is False
        lc = lc.transition("in_progress")
        assert lc.is_terminal is False
        lc = lc.transition("done")
        assert lc.is_terminal is True


class TestProgressClamping:
    def test_progress_clamped_to_100(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", progress=150)
        assert lc.progress == 100

    def test_progress_clamped_to_0(self):
        lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
        lc = lc.transition("in_progress", progress=-10)
        assert lc.progress == 0
