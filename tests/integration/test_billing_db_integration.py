"""DB integration-style tests for billing ledger persistence API."""

from __future__ import annotations

import json
import sys
from unittest.mock import AsyncMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("billing db tests require Python 3.11+", allow_module_level=True)

from chat.database import Database


def test_append_credit_ledger_executes_insert_with_expected_fields():
    db = Database("postgresql://unused")
    pool = AsyncMock()
    db._pool = pool

    async def _run():
        await db.append_credit_ledger(
            user_id="u1",
            event_type="charge",
            task_type="analyze",
            source="on_message",
            request_id="req-1",
            idempotency_key="idem-1",
            command="analyze",
            amount=5,
            balance_before=10,
            balance_after=5,
            metadata={"scenario": "explicit"},
        )

    import asyncio

    asyncio.run(_run())

    pool.execute.assert_awaited_once()
    args = pool.execute.await_args.args
    assert "INSERT INTO chat_credit_ledger" in args[0]
    assert args[1] == "u1"
    assert args[2] == "charge"
    assert args[3] == "analyze"
    assert args[4] == "on_message"
    assert args[5] == "req-1"
    assert args[6] == "idem-1"
    assert args[7] == "analyze"
    assert args[8] == 5
    assert args[9] == 10
    assert args[10] == 5
    assert json.loads(args[11]) == {"scenario": "explicit"}
