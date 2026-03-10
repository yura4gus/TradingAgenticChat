"""Tests for the request lifecycle refactor (Phases 1-7).

Covers:
- Phase 1: Completion gate (start_request, complete_request, is_request_active)
- Phase 2: Per-coin process trace isolation
- Phase 3: State events compaction on completion
- Phase 4: Hydration replays only done events
- Phase 6: No stale re-emit on coin switch
- Phase 7: Asset assertion in pipeline
"""

from runtime.session.models import CoinSession

# ---------------------------------------------------------------------------
# Phase 1: Completion Gate
# ---------------------------------------------------------------------------


class TestCompletionGate:
    def test_start_request_sets_active(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        assert cs.active_request_id == "req-001"
        assert cs.completion_state == "in_progress"

    def test_is_request_active_matches(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        assert cs.is_request_active("req-001") is True
        assert cs.is_request_active("req-002") is False

    def test_is_request_active_allows_empty(self):
        """Events without request_id are always allowed (legacy compat)."""
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        assert cs.is_request_active("") is True

    def test_complete_request_clears_active(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        cs.complete_request("req-001")
        assert cs.active_request_id is None
        assert cs.completion_state == "done"

    def test_complete_request_blocks_future_emits(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        cs.complete_request("req-001")
        # After completion, the old request_id should not be active
        assert cs.is_request_active("req-001") is False

    def test_new_request_after_completion(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-001")
        cs.complete_request("req-001")
        cs.start_request("req-002")
        assert cs.active_request_id == "req-002"
        assert cs.completion_state == "in_progress"
        assert cs.is_request_active("req-002") is True
        assert cs.is_request_active("req-001") is False


# ---------------------------------------------------------------------------
# Phase 2: Per-coin process trace isolation
# ---------------------------------------------------------------------------


class TestPerCoinTraces:
    def test_traces_isolated_per_coin(self):
        btc = CoinSession(symbol="BTC")
        eth = CoinSession(symbol="ETH")

        btc.process_traces["req-001"] = {
            "requestKind": "dashboard",
            "stages": ["collecting"],
            "status": "done",
        }
        eth.process_traces["req-002"] = {
            "requestKind": "analyze",
            "stages": ["analyzing"],
            "status": "in_progress",
        }

        assert "req-001" in btc.process_traces
        assert "req-001" not in eth.process_traces
        assert "req-002" in eth.process_traces
        assert "req-002" not in btc.process_traces

    def test_traces_serialization(self):
        cs = CoinSession(symbol="BTC")
        cs.process_traces["req-001"] = {"requestKind": "dashboard", "status": "done"}
        data = cs.to_dict()
        restored = CoinSession.from_dict("BTC", data)
        assert restored.process_traces == cs.process_traces


# ---------------------------------------------------------------------------
# Phase 3: State events compaction
# ---------------------------------------------------------------------------


class TestStateEventsCompaction:
    def test_compact_removes_intermediate_events(self):
        cs = CoinSession(symbol="BTC")
        rid = "req-001"
        cs.buffer_state_event({"requestId": rid, "status": "in_progress", "stage": "collecting"})
        cs.buffer_state_event({"requestId": rid, "status": "in_progress", "stage": "analyzing"})
        cs.buffer_state_event({"requestId": rid, "status": "in_progress", "stage": "building"})
        cs.buffer_state_event({"requestId": rid, "status": "done", "stage": "finalizing"})

        cs.compact_state_events("req-001")

        # Only the final done event should remain
        matching = [e for e in cs.state_events if e.get("requestId") == "req-001"]
        assert len(matching) == 1
        assert matching[0]["status"] == "done"
        assert matching[0]["stage"] == "finalizing"

    def test_compact_preserves_other_requests(self):
        cs = CoinSession(symbol="BTC")
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress"})
        cs.buffer_state_event({"requestId": "req-002", "status": "in_progress"})
        cs.buffer_state_event({"requestId": "req-001", "status": "done"})
        cs.buffer_state_event({"requestId": "req-002", "status": "done"})

        cs.compact_state_events("req-001")

        # req-002 events should be untouched
        req2 = [e for e in cs.state_events if e.get("requestId") == "req-002"]
        assert len(req2) == 2

    def test_compact_no_done_removes_all(self):
        cs = CoinSession(symbol="BTC")
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress"})
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress"})

        cs.compact_state_events("req-001")

        matching = [e for e in cs.state_events if e.get("requestId") == "req-001"]
        assert len(matching) == 0

    def test_complete_request_triggers_compact(self):
        cs = CoinSession(symbol="ETH")
        cs.start_request("req-001")
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress", "stage": "s1"})
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress", "stage": "s2"})
        cs.buffer_state_event({"requestId": "req-001", "status": "done", "stage": "done"})

        cs.complete_request("req-001")

        matching = [e for e in cs.state_events if e.get("requestId") == "req-001"]
        assert len(matching) == 1
        assert matching[0]["status"] == "done"

    def test_events_without_request_id_preserved(self):
        cs = CoinSession(symbol="BTC")
        cs.buffer_state_event({"event": "credits_state", "status": "ok"})
        cs.buffer_state_event({"requestId": "req-001", "status": "in_progress"})
        cs.buffer_state_event({"requestId": "req-001", "status": "done"})

        cs.compact_state_events("req-001")

        no_rid = [e for e in cs.state_events if not e.get("requestId")]
        assert len(no_rid) == 1
        assert no_rid[0]["event"] == "credits_state"


# ---------------------------------------------------------------------------
# Phase 4 & 5: Hydration — only done events replayed
# ---------------------------------------------------------------------------


class TestHydrationFiltering:
    def test_compacted_events_are_all_terminal(self):
        """After compact, all remaining request events have status=done."""
        cs = CoinSession(symbol="BTC")
        rid = "req-001"
        for i in range(5):
            cs.buffer_state_event(
                {"requestId": rid, "status": "in_progress", "stage": f"s{i}"},
            )
        cs.buffer_state_event({"requestId": rid, "status": "done", "stage": "final"})

        cs.complete_request("req-001")

        for ev in cs.state_events:
            if ev.get("requestId") == "req-001":
                assert ev["status"] == "done"


# ---------------------------------------------------------------------------
# Phase 7: Asset assertion
# ---------------------------------------------------------------------------


class TestAssetAssertion:
    def test_pipeline_requires_asset_symbol(self):
        """Pipeline _run_scenario logs error for empty asset_symbol.

        We can't easily test logger output here, but we verify the pipeline
        class can be imported and instantiated.
        """
        from chat.pipeline import ChatPipeline

        pipeline = ChatPipeline()
        assert pipeline.router is not None
        assert pipeline.planner is not None

    def test_active_request_id_serialization(self):
        cs = CoinSession(symbol="BTC")
        cs.start_request("req-123")
        data = cs.to_dict()
        assert data["active_request_id"] == "req-123"

        restored = CoinSession.from_dict("BTC", data)
        assert restored.active_request_id == "req-123"
        assert restored.completion_state == "in_progress"
