"""Unified setup state machine — single source of truth for cancel/close/confirm/execute.

Every setup state transition goes through ``SetupManager``.  This ensures:
- Idempotent guards (already-terminal setups are ignored)
- ``_setup_version`` always bumped
- ``save_coin_context``, ``send_setup_state``, ``send_flow_state`` always called
- ``pending_plan`` cleared when appropriate
- Race-condition safety ("cancel wins" rule for concurrent execute)

Usage::

    from chat.setup_manager import setup_manager
    cancelled = await setup_manager.cancel_setup(plan_id, source="intent")
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

from logging_config import get_logger

logger = get_logger(__name__)

# Terminal statuses — no further transitions allowed
_TERMINAL_STATUSES = frozenset({"cancelled", "expired", "closed"})


def _cl():
    """Lazy import of chainlit to avoid import errors in test environments."""
    import chainlit as cl  # noqa: F811

    return cl


class SetupManager:
    """Centralized setup state transitions."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_setups() -> dict:
        return _cl().user_session.get("trade_setups", {}) or {}

    @staticmethod
    def _save_setups(setups: dict) -> None:
        _cl().user_session.set("trade_setups", setups)

    @staticmethod
    def _bump_version(setup: dict) -> None:
        setup["_setup_version"] = setup.get("_setup_version", 0) + 1
        setup["updatedAt"] = datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _get_asset_symbol(setup: dict) -> str:
        return str(setup.get("asset", "")).upper()

    @staticmethod
    def _clear_pending_plan_if_match(plan_id: str) -> None:
        cl = _cl()
        current = cl.user_session.get("pending_plan")
        if current and getattr(current, "plan_id", None) == plan_id:
            cl.user_session.set("pending_plan", None)

    @staticmethod
    async def _emit_state(asset_symbol: str, flow_context: str) -> None:
        """Emit setup_state + flow_state + save coin context."""
        from chat.handlers import send_flow_state, send_setup_state
        from chat.session_state import save_coin_context

        await send_setup_state(asset_symbol)
        await send_flow_state(
            "setup_flow",
            status="idle",
            asset_symbol=asset_symbol,
            context=flow_context,
        )
        await save_coin_context(asset_symbol or None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def cancel_setup(self, plan_id: str, *, source: str = "") -> bool:
        """Cancel a setup.  Returns True if the setup was actually cancelled.

        Idempotent: returns False if already in a terminal state or
        if the setup was already executed.
        """
        setups = self._get_setups()
        if plan_id not in setups:
            return False

        setup = setups[plan_id]
        status = setup.get("status", "draft")

        # Already terminal — idempotent no-op
        if status in _TERMINAL_STATUSES:
            return False

        # Executed setups cannot be cancelled — use close_setup instead
        if status == "executed":
            return False

        setup["status"] = "cancelled"
        setup["executionStatus"] = "cancelled"
        self._bump_version(setup)
        self._save_setups(setups)
        self._clear_pending_plan_if_match(plan_id)

        asset_symbol = self._get_asset_symbol(setup)
        await self._emit_state(asset_symbol, f"setup cancelled ({source})")
        logger.info("Setup %s cancelled (source=%s)", plan_id, source)
        return True

    async def close_setup(self, plan_id: str) -> bool:
        """Close (expire) a setup.  Returns True if the setup was actually closed.

        Does NOT close any live position — only stops tracking the setup idea.
        """
        setups = self._get_setups()
        if plan_id not in setups:
            return False

        setup = setups[plan_id]
        status = setup.get("status", "draft")

        # Already terminal — idempotent no-op
        if status in _TERMINAL_STATUSES:
            return False

        prev_status = status
        now_iso = datetime.now(timezone.utc).isoformat()
        setup["status"] = "expired"
        setup["executionStatus"] = setup.get("executionStatus") or "closed"
        setup["closedAt"] = now_iso
        self._bump_version(setup)
        self._save_setups(setups)

        asset_symbol = self._get_asset_symbol(setup)
        await self._emit_state(asset_symbol, "setup closed")
        logger.info("Setup %s closed (was %s)", plan_id, prev_status)
        return True

    async def confirm_setup(self, plan_id: str) -> bool:
        """Mark a setup as confirmed and entering execution.

        Returns True if the setup was successfully confirmed.
        """
        setups = self._get_setups()
        if plan_id not in setups:
            return False

        setup = setups[plan_id]
        status = setup.get("status", "draft")

        if status in _TERMINAL_STATUSES:
            return False
        if status == "executed":
            return False

        now_iso = datetime.now(timezone.utc).isoformat()
        setup["status"] = "active"
        setup["executionStatus"] = "running"
        setup["confirmed"] = True
        setup["confirmedAt"] = now_iso
        self._bump_version(setup)
        self._save_setups(setups)

        asset_symbol = self._get_asset_symbol(setup)
        from chat.handlers import send_flow_state, send_setup_state
        from chat.session_state import save_coin_context

        await send_setup_state(asset_symbol)
        await send_flow_state(
            "execution_flow",
            asset_symbol=asset_symbol,
            context="executing confirmed setup",
        )
        await save_coin_context(asset_symbol or None)
        logger.info("Setup %s confirmed", plan_id)
        return True

    async def mark_executed(
        self,
        plan_id: str,
        position_id: str,
    ) -> bool:
        """Mark a setup as successfully executed with a live position.

        Returns True if the setup was actually marked as executed.
        """
        setups = self._get_setups()
        if plan_id not in setups:
            return False

        setup = setups[plan_id]

        # Cancel wins the race: if cancelled concurrently, don't overwrite
        if setup.get("status") in _TERMINAL_STATUSES:
            return False

        now_iso = datetime.now(timezone.utc).isoformat()
        setup["status"] = "executed"
        setup["executionStatus"] = "filled"
        setup["executed"] = True
        setup["executedAt"] = now_iso
        setup["positionId"] = position_id
        self._bump_version(setup)
        self._save_setups(setups)
        self._clear_pending_plan_if_match(plan_id)

        asset_symbol = self._get_asset_symbol(setup)
        from chat.handlers import send_flow_state, send_setup_state
        from chat.session_state import save_coin_context

        await send_setup_state(asset_symbol)
        await send_flow_state(
            "execution_flow",
            asset_symbol=asset_symbol,
            context="position live",
        )
        await save_coin_context(asset_symbol or None)
        logger.info("Setup %s executed → position %s", plan_id, position_id)
        return True

    async def mark_failed(self, plan_id: str) -> bool:
        """Mark a setup as failed.  Returns True if updated.

        Respects "cancel wins" rule: if status was already set to
        ``"cancelled"`` by a concurrent ``cancel_setup`` call, the
        status field is not overwritten.
        """
        setups = self._get_setups()
        if plan_id not in setups:
            return False

        setup = setups[plan_id]

        if setup.get("status") in _TERMINAL_STATUSES:
            # Cancel wins — don't overwrite terminal status
            pass
        else:
            setup["status"] = "confirmed"  # Revert to confirmed (not executing)
        setup["executionStatus"] = "failed"
        self._bump_version(setup)
        self._save_setups(setups)

        asset_symbol = self._get_asset_symbol(setup)
        await self._emit_state(asset_symbol, "execution failed")
        logger.info("Setup %s marked as failed", plan_id)
        return True


# Module-level singleton
setup_manager = SetupManager()
