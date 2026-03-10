# Session State Audit — Phase 2

> Audit of all `session.get()`/`session.set()` call sites, key types, lifecycles,
> request_id propagation, and asset context flow.

## 1. Session Key Registry

Every key stored in `InMemorySessionAdapter` (via `session.get()`/`session.set()`),
its type, who writes it, who reads it, and its lifecycle.

### 1.1 User & Profile Keys

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `user_id` | `str` | `app.py` (on_chat_start) | `session_state._get_user_id()`, `billing.py` | Session start → session end |
| `user` | `User` (chainlit) | `app.py` (on_chat_start) | `session_state._get_user_id()`, `billing.py` | Session start → session end |
| `profile` | `UserProfile` | `session_state.update_profile()` | `session_state.get_global_profile()`, `actions.py` (12 sites), `command_router.py` | After onboarding → session end |
| `chat_profile` | `str` | `app.py` (on_chat_start) | `app.py` (on_client_message) | Session start → session end |
| `user_env` | `dict` | `app.py` (on_chat_start) | `app.py` (on_client_message) | Session start → session end |

### 1.2 Asset & Trading State Keys (flat, backward-compat)

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `asset` | `Asset` | `session_state.init_session_services()` | `app.py`, `handlers.py` (6 sites), `actions.py` (9 sites), `session_state.py` (3 sites), `message_bus.py` | Session start → session end, updated on coin switch |
| `positions` | `dict[str, Any]` | `_sync_coin_session_to_flat()`, `actions.py` | `handlers.py`, `actions.py`, `command_router.py` | Per-coin, synced on coin switch |
| `last_snapshot` | `dict \| None` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py` | Per-coin, synced on coin switch |
| `pending_plan` | `dict \| None` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py`, `actions.py`, `setup_manager.py` | Per-coin, synced on coin switch |
| `trade_setups` | `dict[str, dict]` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py`, `actions.py`, `command_router.py`, `setup_manager.py` | Per-coin, synced on coin switch |

### 1.3 Request/Flow/Process State Keys (flat, backward-compat)

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `request_state` | `dict \| None` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py` | Per-request, synced on coin switch |
| `flow_state` | `dict \| None` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py`, `actions.py`, `command_router.py` | Per-request, synced on coin switch |
| `pipeline_summary` | `dict \| None` | `_sync_coin_session_to_flat()`, `handlers.py` | `handlers.py`, `actions.py` | Per-request, synced on coin switch |
| `request_asset_map` | `dict[str, str]` | `handlers.py` | `handlers.py` | Session-global, grows per request, not cleaned |
| `process_trace_map` | `dict[str, dict]` | `handlers.py` | `handlers.py` | Session-global |
| `process_llm_compact_cache` | `dict` | `handlers.py` | `handlers.py` | Session-global, LLM compact cache |

### 1.4 Per-Coin Dict Keys (backward-compat shims)

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `coin_sessions` | `dict[str, CoinSession]` | `session_state.py` | `session_state.py` | Session start → session end |
| `state_events_by_coin` | `dict[str, list]` | `handlers.py`, `_sync_coin_session_to_flat()` | `handlers.py`, `session_state.py` | Per-coin, synced |
| `request_states_by_coin` | `dict[str, dict]` | `handlers.py`, `_sync_coin_session_to_flat()` | `session_state.py` | Per-coin, synced |
| `flow_states_by_coin` | `dict[str, dict]` | `handlers.py`, `_sync_coin_session_to_flat()` | `session_state.py` | Per-coin, synced |
| `setup_states_by_coin` | `dict[str, dict]` | `handlers.py`, `_sync_coin_session_to_flat()` | `session_state.py` | Per-coin, synced |
| `pipeline_summaries_by_coin` | `dict[str, list]` | `handlers.py`, `_sync_coin_session_to_flat()` | `session_state.py` | Per-coin, synced |

### 1.5 Service/Agent Keys

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `llm` | `LLMProvider` | `session_state.init_session_services()` | `session_state.init_agent()` | Session start → session end |
| `trade_agent` | `Agent` | `session_state.init_agent()` | `handlers.py` (4 sites) | After onboarding → session end |
| `position_agent` | `PositionAgent` | `session_state.init_session_services()` | `actions.py` | Session start → session end |
| `financial_layer` | `FinancialLayer` | `session_state.init_session_services()` | `actions.py` (3 sites) | Session start → session end |

### 1.6 Billing Keys

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `credit_ledger` | `list[dict]` | `billing.py` | `billing.py` | Session start → session end |
| `billing_charge_keys` | `list[str]` | `billing.py` | `billing.py` | Session start → session end |
| `billing_lock` | `asyncio.Lock` | `billing.py` | `billing.py` | Created on first charge → session end |

### 1.7 Misc Keys

| Key | Type | Written by | Read by | Lifecycle |
|-----|------|-----------|---------|-----------|
| `trace_id` | `str` | `app.py` (on_chat_start, on_client_message) | `app.py` | Session start → session end, refreshed per message |
| `chat_mode` | `str` | `session_state.init_session_services()`, `app.py` | `app.py` | Session start → session end |

---

## 2. Key Count Summary

- **Total unique session keys**: 26
- **Files using session**: 8 (`app.py`, `handlers.py`, `session_state.py`, `actions.py`, `message_bus.py`, `setup_manager.py`, `billing.py`, `command_router.py`)
- **Total GET call sites**: ~120
- **Total SET call sites**: ~60

### Keys by Category

| Category | Count | Keys |
|----------|-------|------|
| User/Profile | 5 | `user_id`, `user`, `profile`, `chat_profile`, `user_env` |
| Asset/Trading (flat) | 5 | `asset`, `positions`, `last_snapshot`, `pending_plan`, `trade_setups` |
| Request/Flow/Process | 6 | `request_state`, `flow_state`, `pipeline_summary`, `request_asset_map`, `process_trace_map`, `process_llm_compact_cache` |
| Per-Coin Dicts | 6 | `coin_sessions`, `state_events_by_coin`, `request_states_by_coin`, `flow_states_by_coin`, `setup_states_by_coin`, `pipeline_summaries_by_coin` |
| Services/Agents | 4 | `llm`, `trade_agent`, `position_agent`, `financial_layer` |
| Billing | 3 | `credit_ledger`, `billing_charge_keys`, `billing_lock` |
| Misc | 2 | `trace_id`, `chat_mode` |

---

## 3. Request ID Propagation

### 3.1 Generation Points

| Location | Pattern | Format |
|----------|---------|--------|
| `app.py:350` (on_client_message) | `uuid.uuid4().hex[:10]` | 10-char hex |
| `chat/actions.py:70` (_action_request_meta) | `uuid.uuid4().hex[:10]` | 10-char hex |

### 3.2 Propagation Chain

```
User Message (app.py)
  └→ route_command(request_id=...)           # kwarg
       └→ request_meta = {"__request_id": request_id, ...}
            └→ handler(asset, profile, params=request_meta)
                 └→ _request_meta(params) extracts __request_id
                      ├→ send_request_state(request_id=...)
                      ├→ send_flow_state(request_id=...)
                      ├→ send_process_state(request_id=...)
                      ├→ run_billed(request_id=...)
                      └→ CoinSession.start_request(request_id)
```

### 3.3 Request→Asset Guard

`_guard_request_asset()` in `handlers.py:262` maps `request_id → asset_symbol`
in `session["request_asset_map"]` to prevent concurrent requests from
cross-contaminating asset context. This mapping is never cleaned up.

### 3.4 Terminal State Tracking

`CoinSession.complete_request(request_id)` clears `active_request_id` and
compacts `state_events` (removes intermediate events, keeps only final).

### 3.5 Gaps

1. **`request_asset_map` never cleaned** — grows unbounded per session
2. **Widget events not tagged with request_id** in `send_widget()` — only state events carry it
3. **`process_trace_map` is session-global** — not per-coin, may cause confusion on coin switch

---

## 4. Asset Context Propagation

### 4.1 Source of Truth

`session.get("asset")` → `Asset` object. Set once in `init_session_services()`,
updated on coin switch via `actions.on_set_asset_context()`.

### 4.2 Flow Diagram

```
Session Start → init_session_services(asset) → session.set("asset", asset)
                                              → restore_coin_context(symbol)
                                              → _sync_coin_session_to_flat(cs)

User Message → app.py reads session.get("asset")
             → route_command(text, profile, asset)
             → handler(asset, profile, params)  # asset as parameter

Coin Switch  → save_coin_context(prev_symbol)  # persist old state
             → session.set("asset", new_asset)
             → restore_coin_context(new_symbol)  # load new state
             → _sync_coin_session_to_flat(cs)    # flat keys = new coin
```

### 4.3 Dual-Path Problem

Handlers receive `asset` as a **parameter** but also read it from **session**.
This creates two paths:

| Pattern | Example | Risk |
|---------|---------|------|
| Parameter (correct) | `handle_sentiment(asset: Asset, ...)` | Safe — bound at call site |
| Session read (fragile) | `session.get("asset")` in `send_widget()` | May return different asset if coin switched mid-request |
| Token override from params | `params.get("token", asset.symbol)` | May diverge from session asset |

**6 handler-internal `session.get("asset")` sites** that should use the parameter instead:
- `handlers.py:221` (send_widget fallback)
- `handlers.py:310` (send_request_state fallback)
- `handlers.py:713` (send_flow_state)
- `handlers.py:849` (send_asset_state)
- `handlers.py:891` (send_setup_state)
- `handlers.py:2072` (handle_status — no asset param at all)

### 4.4 Backward Compatibility Sync

`_sync_coin_session_to_flat()` and `_sync_flat_to_coin_session()` maintain
bidirectional sync between CoinSession and flat session keys. This is needed
because handlers still write to flat keys directly.

---

## 5. State Lifecycle Summary

### 5.1 Five Parallel State Systems

| System | Session Key | CoinSession Field | Emitter | Consumer |
|--------|------------|-------------------|---------|----------|
| Request State | `request_state` | `request_state` | `send_request_state()` | Frontend progress UI |
| Process State | (emitted, not stored flat) | — | `send_process_state()` | Frontend stage tracker |
| Flow State | `flow_state` | `flow_state` | `send_flow_state()` | Frontend flow UI |
| Setup State | (in `trade_setups`) | `setup_state` | `send_setup_state()` | Frontend setup cards |
| Pipeline Summary | `pipeline_summary` | `pipeline_summaries[-1]` | `send_pipeline_summary()` | Frontend summary card |

### 5.2 request_state vs process_state

- **request_state**: High-level progress (`in_progress` / `done` / `stopped`), one per request
- **process_state**: Granular stage tracking (`collecting` → `analyzing` → `building`), multiple per request
- Both carry `requestId` and `requestKind`
- `request_state` is stored in session; `process_state` is fire-and-forget to frontend

---

## 6. Typed SessionState Contract

See `chat/typed_session.py` for the implementation. Property accessors replace
raw `session.get("key")` / `session.set("key", value)` with typed, documented
properties that make the session contract explicit and IDE-discoverable.

### Migration Path

1. Import `from chat.typed_session import typed_session` (alias: `ts`)
2. Replace `session.get("profile")` → `ts.profile`
3. Replace `session.set("profile", p)` → `ts.profile = p`
4. Existing `session.get()`/`session.set()` continues to work (same backing store)
5. Migrate file-by-file, no big-bang required

---

## 7. Handler Context Contract

See `chat/handler_context.py` for the implementation. Every handler entry/exit
is logged with structured context: `{trace_id, sid, asset, request_id, handler}`.

### Usage

```python
from chat.handler_context import handler_span

async def handle_sentiment(asset, profile, params):
    async with handler_span("sentiment", asset, params) as ctx:
        request_id = ctx.request_id
        # ... handler logic ...
```

---

## 8. Recommendations (for Phase 3+)

1. **Eliminate flat key sync** — migrate all handler code to use `CoinSession` directly,
   then remove `_sync_coin_session_to_flat()` / `_sync_flat_to_coin_session()`
2. **Clean up request_asset_map** — add TTL or cleanup on request completion
3. **Move process_trace_map to CoinSession** — already has `process_traces` field
4. **Pass asset as parameter everywhere** — eliminate session reads inside handlers
5. **Unify request_state/process_state** — process_state stages should be sub-events of request_state
