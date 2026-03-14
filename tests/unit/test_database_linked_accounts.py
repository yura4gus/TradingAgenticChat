from __future__ import annotations

import sys
import uuid

import pytest

if sys.version_info < (3, 11):
    pytest.skip("database linked-account tests require Python 3.11+", allow_module_level=True)

from chat.database import Database


class _FakeConn:
    def __init__(self) -> None:
        self.owned_links: dict[tuple[str, str], str] = {}
        self.executed: list[tuple[str, tuple]] = []

    async def fetchrow(self, query: str, *params):
        if "FROM user_linked_accounts" in query:
            provider = str(params[0])
            provider_account_id = str(params[1])
            owner = self.owned_links.get((provider, provider_account_id))
            if owner:
                return {"user_id": owner}
            return None
        return None

    async def execute(self, query: str, *params):
        self.executed.append((query, params))
        # params: user_id, provider, provider_account_id, username, display_name
        self.owned_links[(str(params[1]), str(params[2]))] = str(params[0])
        return "INSERT 0 1"


@pytest.mark.asyncio
async def test_upsert_linked_accounts_idempotent_same_user() -> None:
    db = Database()
    conn = _FakeConn()
    user_id = str(uuid.uuid4())
    claims = {
        "telegram": {"id": "1001", "username": "tg_alice", "name": "Alice TG"},
        "x": {"id": "x-500", "username": "alice_x", "name": "Alice X"},
    }

    await db._upsert_linked_accounts(conn, user_id=user_id, claims=claims)
    first_count = len(conn.executed)

    await db._upsert_linked_accounts(conn, user_id=user_id, claims=claims)
    second_count = len(conn.executed)

    assert first_count == 2
    assert second_count == 4
    assert conn.owned_links[("telegram", "1001")] == user_id
    assert conn.owned_links[("x", "x-500")] == user_id


@pytest.mark.asyncio
async def test_upsert_linked_accounts_skips_other_owner_provider_id() -> None:
    db = Database()
    conn = _FakeConn()
    owner_a = str(uuid.uuid4())
    owner_b = str(uuid.uuid4())

    conn.owned_links[("telegram", "1001")] = owner_a
    claims = {
        "telegram": {"id": "1001", "username": "other_user", "name": "Other"},
    }

    await db._upsert_linked_accounts(conn, user_id=owner_b, claims=claims)

    assert len(conn.executed) == 0
    assert conn.owned_links[("telegram", "1001")] == owner_a
