"""Centralized billing flow for command/template/action execution.

This module provides a deterministic credit lifecycle:
  authorize -> execute business handler -> charge once -> emit state -> ledger record
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from chat.database import get_database
from chat.message_bus import bus
from runtime.session.adapter import session
from runtime.session.state import credit_manager, update_profile
from logging_config import get_logger
from models.user_profile import SubscriptionTier, UserProfile

logger = get_logger(__name__)


def _user_id() -> str:
    try:
        uid = session.get("user_id")
        if uid:
            return str(uid)
        user = session.get("user")
        if user and hasattr(user, "identifier"):
            return str(user.identifier)
    except Exception:
        pass
    return "anon"


def _append_session_ledger(entry: dict[str, Any]) -> None:
    ledger = list(session.get("credit_ledger", []) or [])
    ledger.append(entry)
    session.set("credit_ledger", ledger[-200:])


def _seen_charge(idempotency_key: str) -> bool:
    if not idempotency_key:
        return False
    seen = set(session.get("billing_charge_keys", []) or [])
    return idempotency_key in seen


def _mark_charge_seen(idempotency_key: str) -> None:
    if not idempotency_key:
        return
    seen = list(session.get("billing_charge_keys", []) or [])
    if idempotency_key in seen:
        return
    seen.append(idempotency_key)
    session.set("billing_charge_keys", seen[-500:])


def _billing_lock() -> asyncio.Lock:
    lock = session.get("billing_lock")
    if isinstance(lock, asyncio.Lock):
        return lock
    lock = asyncio.Lock()
    session.set("billing_lock", lock)
    return lock


def _effective_idempotency_key(
    idempotency_key: str,
    *,
    source: str,
    task_type: str,
    request_id: str,
    command: str,
) -> str:
    if idempotency_key:
        return idempotency_key
    if request_id:
        return f"{source}:{task_type}:{request_id}:{command.strip().lower()}"
    return ""


async def _emit_credits_state(profile: UserProfile) -> None:
    from chat.handlers import send_credits_state

    await send_credits_state(profile)


async def _persist_ledger(entry: dict[str, Any]) -> None:
    db = await get_database()
    if not db:
        return
    try:
        await db.append_credit_ledger(
            user_id=entry["user_id"],
            event_type=entry["event_type"],
            task_type=entry["task_type"],
            source=entry["source"],
            request_id=entry.get("request_id", ""),
            idempotency_key=entry.get("idempotency_key", ""),
            command=entry.get("command", ""),
            amount=entry["amount"],
            balance_before=entry["balance_before"],
            balance_after=entry["balance_after"],
            metadata=entry.get("metadata", {}),
        )
    except Exception:
        logger.warning("Failed to persist billing ledger row")


async def _write_ledger_entry(entry: dict[str, Any]) -> None:
    _append_session_ledger(entry)
    await _persist_ledger(entry)
    try:
        await send_billing_ledger_state()
    except Exception:
        logger.debug("Skipping billing ledger state emit in current context")


async def ensure_can_run(
    profile: UserProfile,
    task_type: str,
    *,
    requires_deposit: bool = False,
    deposit_task_type: str | None = None,
) -> bool:
    """Gate execution by deposit + credit affordability rules."""
    deposit_key = deposit_task_type or task_type
    if requires_deposit and credit_manager.requires_deposit(profile, deposit_key):
        await bus.send_message(credit_manager.render_deposit_prompt())
        return False
    if not credit_manager.can_afford(profile, task_type):
        await bus.send_message(credit_manager.render_exhausted_prompt(profile))
        return False
    return True


async def charge_task(
    profile: UserProfile,
    task_type: str,
    *,
    source: str,
    command: str = "",
    request_id: str = "",
    idempotency_key: str = "",
    metadata: dict[str, Any] | None = None,
) -> UserProfile:
    """Charge task once, emit state, and record ledger entry."""
    effective_key = _effective_idempotency_key(
        idempotency_key,
        source=source,
        task_type=task_type,
        request_id=request_id,
        command=command,
    )

    async with _billing_lock():
        if _seen_charge(effective_key):
            logger.info(
                "Skipping duplicate billing charge",
                extra={
                    "event": "billing_duplicate_skip",
                    "task_type": task_type,
                    "source": source,
                    "idempotency_key": effective_key,
                },
            )
            return profile

        before = int(profile.credits_balance)
        updated = credit_manager.spend(profile, task_type)
        after = int(updated.credits_balance)
        charged = max(0, before - after)
        cost = int(credit_manager.get_task_cost(task_type).value)

        await update_profile(updated)
        await _emit_credits_state(updated)
        _mark_charge_seen(effective_key)

        entry = {
            "event_type": "charge",
            "task_type": task_type,
            "source": source,
            "request_id": request_id,
            "idempotency_key": effective_key,
            "command": command,
            "amount": charged,
            "cost": cost,
            "balance_before": before,
            "balance_after": after,
            "tier": updated.subscription_tier.value,
            "user_id": _user_id(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata or {},
        }
        await _write_ledger_entry(entry)

    logger.info(
        "Credits charged",
        extra={
            "event": "credit_spent",
            "task": task_type,
            "source": source,
            "command": command,
            "cost": cost,
            "charged": charged,
            "before": before,
            "after": after,
            "request_id": request_id,
        },
    )

    if (
        updated.subscription_tier == SubscriptionTier.FREE
        and updated.credits_balance <= 5
        and updated.credits_balance > 0
        and updated.deposit_amount_usd < 100
    ):
        await bus.send_message(credit_manager.render_first_value_prompt(updated))
    elif updated.subscription_tier == SubscriptionTier.FREE and updated.credits_balance <= 0:
        await bus.send_message(credit_manager.render_exhausted_prompt(updated))

    return updated


async def record_billing_event(
    profile: UserProfile,
    *,
    event_type: str,
    task_type: str,
    source: str,
    command: str = "",
    request_id: str = "",
    idempotency_key: str = "",
    amount: int = 0,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Record non-charge billing event (free/denied/failed/skipped)."""
    effective_key = _effective_idempotency_key(
        idempotency_key,
        source=source,
        task_type=task_type,
        request_id=request_id,
        command=command,
    )

    async with _billing_lock():
        if _seen_charge(effective_key):
            return
        if effective_key:
            _mark_charge_seen(effective_key)

        balance = int(profile.credits_balance)
        entry = {
            "event_type": event_type,
            "task_type": task_type,
            "source": source,
            "request_id": request_id,
            "idempotency_key": effective_key,
            "command": command,
            "amount": int(amount),
            "cost": 0,
            "balance_before": balance,
            "balance_after": balance,
            "tier": profile.subscription_tier.value,
            "user_id": _user_id(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata or {},
        }
        await _write_ledger_entry(entry)


async def run_billed(
    profile: UserProfile,
    task_type: str,
    *,
    source: str,
    operation: Callable[[], Awaitable[None]],
    requires_deposit: bool = False,
    deposit_task_type: str | None = None,
    command: str = "",
    request_id: str = "",
    idempotency_key: str = "",
    metadata: dict[str, Any] | None = None,
) -> UserProfile | None:
    """Execute an operation with deterministic billing lifecycle."""
    if not await ensure_can_run(
        profile,
        task_type,
        requires_deposit=requires_deposit,
        deposit_task_type=deposit_task_type,
    ):
        await record_billing_event(
            profile,
            event_type="denied",
            task_type=task_type,
            source=source,
            command=command,
            request_id=request_id,
            idempotency_key=idempotency_key,
            metadata={"reason": "affordability_or_deposit"},
        )
        return None

    try:
        await operation()
    except Exception:
        await record_billing_event(
            profile,
            event_type="failed",
            task_type=task_type,
            source=source,
            command=command,
            request_id=request_id,
            idempotency_key=idempotency_key,
            metadata={"reason": "operation_error"},
        )
        raise
    # Enrich metadata with dynamic cost breakdown from source tracker
    enriched_metadata = dict(metadata or {})
    try:
        from chat.source_tracker import get_tracker

        tracker = get_tracker()
        if tracker:
            sources = tracker.get_sources()
            agents = tracker.get_agents()
            enriched_metadata["dynamic_cost"] = {
                "sources_count": len(sources),
                "agents_count": len(agents),
                "total_tokens": tracker.total_tokens,
                "data_mode": tracker.get_data_mode(),
            }
    except Exception:
        pass

    return await charge_task(
        profile,
        task_type,
        source=source,
        command=command,
        request_id=request_id,
        idempotency_key=idempotency_key,
        metadata=enriched_metadata,
    )


async def send_billing_ledger_state() -> None:
    """Emit compact ledger tail to frontend debug state stream."""
    rows = list(session.get("credit_ledger", []) or [])
    payload = {
        "event": "billing_ledger_state",
        "items": rows[-20:],
    }
    await bus.send_state(payload)
