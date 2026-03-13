from chat.identity_bootstrap import (
    derive_username_candidates,
    extract_linked_accounts,
    normalize_username,
    username_with_suffix,
)


def test_normalize_username_basic() -> None:
    assert normalize_username("John Doe") == "john_doe"
    assert normalize_username("---A$B***") == "ab"


def test_normalize_username_digit_prefix() -> None:
    assert normalize_username("123abc") == "user_123abc"


def test_derive_username_candidates_has_fallback() -> None:
    claims = {"name": "Alpha User"}
    candidates = derive_username_candidates(claims, "auth|12345")
    assert candidates[0] == "alpha_user"
    assert any(c.startswith("user_") for c in candidates)


def test_username_with_suffix() -> None:
    assert username_with_suffix("alice", 0) == "alice"
    assert username_with_suffix("alice", 1) == "alice_2"


def test_extract_linked_accounts_dedupes_and_maps() -> None:
    claims = {
        "telegram": {"id": 1001, "username": "tg_user", "name": "TG"},
        "telegram_id": "1001",
        "x": {"id": "x-77", "username": "x_user", "name": "X Name"},
    }
    links = extract_linked_accounts(claims)
    assert len(links) == 2
    providers = {item["provider"] for item in links}
    assert providers == {"telegram", "x"}
