"""Unified runtime layer — single source of truth for session, state, and process management.

This package consolidates all runtime concerns that were previously
scattered across ``chat/`` and ``trading_chat/``:

- ``runtime.contracts`` — event/command envelopes, enums
- ``runtime.types`` — public type re-exports
- ``runtime.guards`` — invariant enforcement (bindings, terminal states, idempotency)
- ``runtime.session`` — session adapter, state, models, typed bindings
- ``runtime.requests`` — handler context and request lifecycle
- ``runtime.events`` — event store, read models, gateway
"""
