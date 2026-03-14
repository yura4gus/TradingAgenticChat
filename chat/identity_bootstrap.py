"""Helpers for identity bootstrap and linked account extraction."""

from __future__ import annotations

import re
from typing import Any

_USERNAME_MAX_LEN = 32
_USERNAME_RE = re.compile(r"[^a-z0-9_]+")
_UNDERSCORE_RE = re.compile(r"_+")


def normalize_username(value: str, *, fallback: str = "") -> str:
    raw = (value or "").strip().lower()
    raw = raw.replace("-", "_").replace(" ", "_")
    username = _USERNAME_RE.sub("", raw)
    username = _UNDERSCORE_RE.sub("_", username).strip("_")
    if not username:
        username = (fallback or "").strip().lower()
        username = _USERNAME_RE.sub("", username)
        username = _UNDERSCORE_RE.sub("_", username).strip("_")
    if not username:
        username = "user"
    if username[0].isdigit():
        username = f"user_{username}"
    return username[:_USERNAME_MAX_LEN]


def derive_username_candidates(claims: dict[str, Any], external_id: str) -> list[str]:
    candidates: list[str] = []
    for key in ("preferred_username", "nickname", "username", "name"):
        value = claims.get(key)
        if isinstance(value, str) and value.strip():
            candidates.append(value)

    ext_suffix = re.sub(r"[^a-zA-Z0-9]", "", external_id or "")[:8]
    fallback = f"user_{ext_suffix}" if ext_suffix else "user"

    normalized: list[str] = []
    for item in candidates:
        norm = normalize_username(item, fallback=fallback)
        if norm and norm not in normalized:
            normalized.append(norm)

    if fallback not in normalized:
        normalized.append(normalize_username(fallback, fallback="user"))

    return normalized


def username_with_suffix(base: str, attempt: int) -> str:
    if attempt <= 0:
        return base
    suffix = f"_{attempt + 1}"
    max_base_len = max(1, _USERNAME_MAX_LEN - len(suffix))
    return f"{base[:max_base_len]}{suffix}"


def extract_linked_accounts(claims: dict[str, Any]) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []

    tg = claims.get("telegram")
    if isinstance(tg, dict):
        tg_id = str(tg.get("id") or "").strip()
        if tg_id:
            links.append(
                {
                    "provider": "telegram",
                    "provider_account_id": tg_id,
                    "username": str(tg.get("username") or "").strip(),
                    "display_name": str(tg.get("name") or "").strip(),
                }
            )
    elif claims.get("telegram_id"):
        links.append(
            {
                "provider": "telegram",
                "provider_account_id": str(claims.get("telegram_id", "")).strip(),
                "username": str(claims.get("telegram_username") or "").strip(),
                "display_name": str(claims.get("telegram_name") or "").strip(),
            }
        )

    x_claim = claims.get("x")
    if isinstance(x_claim, dict):
        x_id = str(x_claim.get("id") or "").strip()
        if x_id:
            links.append(
                {
                    "provider": "x",
                    "provider_account_id": x_id,
                    "username": str(x_claim.get("username") or "").strip(),
                    "display_name": str(x_claim.get("name") or "").strip(),
                }
            )
    elif claims.get("x_id"):
        links.append(
            {
                "provider": "x",
                "provider_account_id": str(claims.get("x_id", "")).strip(),
                "username": str(claims.get("x_username") or "").strip(),
                "display_name": str(claims.get("x_name") or "").strip(),
            }
        )

    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in links:
        provider = item.get("provider", "").strip()
        account_id = item.get("provider_account_id", "").strip()
        if not provider or not account_id:
            continue
        key = (provider, account_id)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped
