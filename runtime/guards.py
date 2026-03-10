"""Runtime invariant guards for the v2 event system.

Enforces the non-negotiable invariants from the migration plan:

1. **Immutable binding:** ``request_id → context_id`` once set, never changed
2. **Terminal exactly-once:** ``done|failed|cancelled|stopped`` — max one per request
3. **Idempotency registry:** duplicate command/event IDs are silently dropped

Canonical location: ``runtime.guards``
Backward-compatible import: ``trading_chat.guards``

Usage::

    from runtime.guards import Guards
    guards = Guards()
    guards.bind_request("r-1", "coin:ETH")       # OK
    guards.bind_request("r-1", "coin:BTC")        # raises ContextBindingViolation
    guards.mark_terminal("r-1", "done")           # OK
    guards.mark_terminal("r-1", "failed")         # raises TerminalStateViolation
    guards.check_idempotency("cmd-1")             # True (first time)
    guards.check_idempotency("cmd-1")             # False (duplicate)
"""

from __future__ import annotations

from runtime.contracts import TerminalStatus


class GuardViolation(Exception):
    """Base class for guard violations."""


class ContextBindingViolation(GuardViolation):
    """Raised when a request_id is bound to a different context_id."""


class TerminalStateViolation(GuardViolation):
    """Raised when a request_id already has a terminal status."""


class Guards:
    """Stateful guard that tracks bindings, terminal states, and idempotency.

    One instance per user session (or per event store scope).
    """

    def __init__(self) -> None:
        # request_id → context_id (immutable once set)
        self._bindings: dict[str, str] = {}
        # request_id → terminal status (at most one)
        self._terminals: dict[str, TerminalStatus] = {}
        # idempotency keys seen
        self._seen_keys: set[str] = set()

    # --- Invariant 1: Immutable request→context binding ---

    def bind_request(self, request_id: str, context_id: str) -> None:
        """Bind a request_id to a context_id (immutable).

        Raises ``ContextBindingViolation`` if already bound to a different context.
        """
        existing = self._bindings.get(request_id)
        if existing is not None and existing != context_id:
            raise ContextBindingViolation(
                f"request {request_id!r} already bound to {existing!r}, "
                f"cannot rebind to {context_id!r}"
            )
        self._bindings[request_id] = context_id

    def get_binding(self, request_id: str) -> str | None:
        """Return the context_id a request is bound to, or None."""
        return self._bindings.get(request_id)

    # --- Invariant 2: Terminal exactly-once ---

    def mark_terminal(self, request_id: str, status: str | TerminalStatus) -> None:
        """Record a terminal status for a request (at most once).

        Raises ``TerminalStateViolation`` if the request already has a terminal status.
        """
        ts = TerminalStatus(status)
        existing = self._terminals.get(request_id)
        if existing is not None:
            raise TerminalStateViolation(
                f"request {request_id!r} already terminal ({existing.value}), cannot set {ts.value}"
            )
        self._terminals[request_id] = ts

    def is_terminal(self, request_id: str) -> bool:
        """Return whether a request has reached a terminal status."""
        return request_id in self._terminals

    def get_terminal_status(self, request_id: str) -> TerminalStatus | None:
        """Return the terminal status for a request, or None."""
        return self._terminals.get(request_id)

    # --- Invariant 3: Idempotency ---

    def check_idempotency(self, key: str) -> bool:
        """Return True if this key is new, False if it's a duplicate.

        Registers the key so subsequent calls with the same key return False.
        """
        if key in self._seen_keys:
            return False
        self._seen_keys.add(key)
        return True

    # --- Cleanup ---

    def clear_request(self, request_id: str) -> None:
        """Remove all guard state for a request (e.g. on context cleanup)."""
        self._bindings.pop(request_id, None)
        self._terminals.pop(request_id, None)

    def clear_all(self) -> None:
        """Reset all guard state (for testing)."""
        self._bindings.clear()
        self._terminals.clear()
        self._seen_keys.clear()

    # --- Introspection ---

    @property
    def binding_count(self) -> int:
        return len(self._bindings)

    @property
    def terminal_count(self) -> int:
        return len(self._terminals)
