# Architecture Audit & Refactoring Plan (v2)

**Date:** 2026-03-10 (updated after Phase 1 completion)
**Scope:** Full codebase audit — routing, state, sessions, process lifecycle, widget contracts, maintainability, debuggability, scalability, team collaboration

---

## 1. Executive Summary

The project has **~79,000 lines** across ~200 source files. The architecture has grown organically and accumulated significant technical debt. Phase 1 refactoring (command routing extraction) has been completed; this document reflects the post-Phase 1 state and lays out the remaining work.

### Phase 1 Results (COMPLETED)

| Change | Before | After |
|--------|--------|-------|
| `app.py` | 1,001 lines | **402 lines** (-60%) |
| Command catalog | 3 duplicate copies | **1 source of truth** (`chat/help.py`) |
| Routing | 460-line if/elif | **Declarative table** (`chat/command_router.py`) |
| `handle_natural_language` help branch | Inline catalog copy | **Imports from `chat/help.py`** |

### Remaining Critical Files

| File | Lines | Severity | Core Problem |
|------|-------|----------|-------------|
| `chat/handlers.py` | 3,023 | CRITICAL | God module — 30+ handlers, state emitters, hydration, NL fallback |
| `ChatView.tsx` | 2,062 | CRITICAL | God component — 20+ useState, 13 UI sections, 175-line useMemo |
| `chat.scss` | 1,822 | HIGH | Monolithic stylesheet — no component alignment |
| `chat/actions.py` | 921 | MEDIUM | Flat action handlers — no domain grouping |
| `widgets/html/base.py` | 821 | MEDIUM | 530 lines of CSS string inside Python |
| `chat-client.ts` | 562 | MEDIUM | Atoms + socket + hooks in one file |
| `chat/command_router.py` | 503 | OK | New file, but context dispatchers can be trimmed later |

---

## 2. Core Architecture Issues

These are not just "big files" — they are structural problems in how the system manages routing, state, sessions, process lifecycle, and widget contracts. Splitting files without fixing these will just spread the chaos.

### 2.1 Session / State Architecture (CRITICAL)

The entire backend state system runs through a global `session` adapter (`chat/session_adapter.py`) — an `InMemorySessionAdapter` that stores per-SID dicts, accessed via `contextvars` binding.

**Current state flow:**
```
bind_sid(sid)  →  session.get("asset")  →  session.set("positions", {...})
                  session.get("profile")     session.set("trade_setups", {...})
                  session.get("flow_state")  session.set("state_events_by_coin", {...})
```

**Problems:**
1. **Implicit global** — every function reaches into `session.get()`/`session.set()` with string keys. No type safety, no autocomplete, no contract.
2. **Fragile under concurrency** — if two async tasks run for the same SID (e.g., overlapping commands), they silently overwrite each other's state.
3. **State scattered across layers** — `CoinSession` dataclass holds per-coin state, but flat session keys (`positions`, `pending_plan`, `trade_setups`) are also used directly, with manual `_sync_coin_session_to_flat()` bridging.
4. **Legacy sync baggage** — `_sync_by_coin_dict()`, `state_events_by_coin` dict, manual `save_coin_context()`/`restore_coin_context()` for tab switches.
5. **No cleanup guarantees** — if `unbind_sid()` doesn't fire (crash, timeout), the store leaks.

**This affects:**
- Session restore bugs (partial hydration)
- Cross-session bleed (asset mismatch warnings in logs)
- Race conditions during rapid coin switching
- Unpredictable cancel/confirm flow when state gets stale
- Process cards showing ghost "in_progress" after real completion

**Target state model:**
```python
@dataclass
class SessionState:
    """Typed, auditable session state. Replaces string-key get/set."""
    sid: str
    asset: Asset
    profile: UserProfile
    coin_sessions: dict[str, CoinSession]
    active_coin: str
    flow_state: FlowState
    # ... all state is explicit, typed, and owned here
```

**Migration path:**
1. Define `SessionState` dataclass with all known keys (audit existing `session.get()` calls)
2. Add `SessionState` property accessors that wrap `session.get()`/`session.set()` with types
3. Gradually replace raw `session.get("key")` with `state.key` across handlers
4. Once all access goes through typed properties, swap the backing store

### 2.2 Asset Context Pipeline (CRITICAL)

After observed BTC→ETH/BNB asset bleed issues, asset context propagation needs explicit audit.

**Asset source of truth chain:**
```
User clicks tab (frontend)
  → setChatProfile(symbol)
  → disconnect() + connect({ userEnv: { selected_asset: symbol } })
    → on_connect(sid) — stores user_env
    → _on_chat_start(sid) — reads user_env.selected_asset → init_session_services(asset)
      → session.set("asset", asset)
      → restore_coin_context(symbol) — loads CoinSession
```

**Where asset can diverge:**
1. `_guard_request_asset()` in handlers.py (lines 262-290) — maps request_id→asset, can override incoming asset
2. `handle_natural_language` — extracts asset from text via regex, may differ from session asset
3. `_asset_from_text()` in command_router — same, for context intents
4. Hot commands — carry `payload.value` with asset symbol, may be stale after switch
5. Widget rendering — receives `asset` parameter, can mismatch active session

**Target:**
- Asset is set exactly once per request (at routing entry point)
- All downstream functions receive `asset` explicitly, never re-read from session
- `_guard_request_asset()` logs and blocks mismatches, doesn't silently override
- Asset switching is atomic: disconnect → clear → set → reconnect → hydrate

### 2.3 Process State Lifecycle (HIGH)

Multiple parallel state systems track what's happening:

| System | Who generates | Where stored | Who consumes |
|--------|--------------|-------------|-------------|
| `request_state` | `send_request_state()` | Emitted via bus → frontend stateEvents | ChatView requestCards useMemo |
| `process_state` | `send_process_state()` | Emitted via bus → frontend stateEvents | ChatView requestCards useMemo |
| `flow_state` | `send_flow_state()` | session + CoinSession | Context intent resolution |
| `setup_state` | `send_setup_state()` | session + CoinSession | Frontend setup tracker |
| `pipeline_summary` | `send_pipeline_summary()` | CoinSession.pipeline_summaries | Frontend pipeline panel |

**Problems:**
1. `request_state` and `process_state` both model "progress of a request" — overlapping concepts
2. Frontend receives both and must merge/deduplicate in a 175-line useMemo
3. Completion gating logic (`_GATED_DONE_KINDS`, `_completion_gate_delay`) adds complexity to `send_request_state()`
4. `flow_state` is a separate thing from request/process but affects routing decisions
5. State events are buffered in `CoinSession.state_events` for hydration replay, but only terminal events replay — intermediate ones are skipped, causing confusing gaps
6. No explicit state machine — states transition via string comparisons ("in_progress", "done", "stopped")

**Target:**
- Single `RequestLifecycle` model: accepted → routing → stages[] → done/stopped/failed
- Process state and request state unified into one event type
- Explicit state machine with typed transitions
- Frontend receives a single stream, doesn't need 175-line merge logic

### 2.4 Observability / Debugging Infrastructure (HIGH)

Currently the project has good structured logging (`logging_config.py`, `bind_trace_id()`), but debugging production issues is still hard because:

1. **request_id** is generated at routing entry but not always propagated to all downstream calls
2. **session_id** (Socket.IO sid) is bound via contextvars but not included in all log events
3. **coin symbol** is not consistently included in log context
4. **Handler start/finish** is not uniformly logged — some handlers log, some don't
5. **Widget build events** are logged but not linked to request_id
6. **Process state transitions** are not logged as structured events (only emitted via bus)

**Target: Every log line includes `{trace_id, sid, asset, request_id}`**

Implementation:
```python
# Structured context manager for all handlers
@contextmanager
def handler_context(name: str, asset: str, request_id: str):
    logger.info("Handler started", extra={"handler": name, "asset": asset, "request_id": request_id})
    try:
        yield
    except Exception:
        logger.exception("Handler failed", extra={"handler": name, "asset": asset, "request_id": request_id})
        raise
    finally:
        logger.info("Handler finished", extra={"handler": name, "asset": asset, "request_id": request_id})
```

---

## 3. File-Level Analysis

### 3.1 `chat/handlers.py` (3,023 lines) — CRITICAL

**Current structure post-Phase 1:**
```
Lines 1-60:      Imports (57 lines)
Lines 62-160:    Hydration/state replay helpers (5 functions)
Lines 162-210:   Stage labels, constants
Lines 211-260:   send_widget() + asset guard
Lines 293-580:   send_request_state(), send_process_state() — progress tracking
Lines 582-835:   send_flow_state(), send_pipeline_summary(), helper functions
Lines 835-970:   State emitters: send_credits_state, send_asset_state, send_setup_state, etc.
Lines 973-1015:  WidgetBatch class, check_credits
Lines 1018-1730: Individual widget handlers — 712 lines
Lines 1736-1875: handle_dashboard — 140 lines
Lines 1877-2213: handle_analyze, handle_trade_plan — 155 lines
Lines 2214-2456: handle_natural_language — ~240 lines (catalog duplication removed in Phase 1)
Lines 2456-3023: Template handlers
```

**What changed in Phase 1:** The help catalog duplication in `handle_natural_language` now imports from `chat/help.py`. But the function still has ~240 lines of keyword matching that partially duplicates intent routing.

**Remaining problems:**
1. **30+ public functions** — impossible to navigate
2. **Mixed abstraction levels** — state emitters, hydration logic, widget handlers, NL fallback all together
3. **`handle_natural_language`** (~240 lines) is still a keyword-based fallback that re-implements parts of intent routing. It should be a **thin adapter** that either delegates to the LLM follow-up or says "I don't understand"
4. **Every handler repeats** the same lifecycle: get request meta → send progress → fetch data → render widget → LLM summary → send done

**Target structure:**
```
chat/handlers/
├── __init__.py              # Re-exports for backward compat
├── state_emitters.py        # send_request_state, send_process_state, etc. (~300 lines)
├── hydration.py             # send_full_hydration, send_coin_state_replay (~100 lines)
├── lifecycle.py             # Handler lifecycle utilities (replaces BaseHandler)
├── constants.py             # STAGE_LABELS, _EXPANDED_KINDS, _PROCESS_STANDARD (~80 lines)
├── dashboard.py             # handle_dashboard (~150 lines)
├── analysis.py              # handle_analyze, handle_btc_analysis (~200 lines)
├── trade.py                 # handle_trade_plan, handle_trade_ideas, handle_daily_alpha (~300 lines)
├── market_data.py           # handle_sentiment, handle_whale_tracker, etc. (~300 lines)
├── portfolio.py             # handle_portfolio_analysis, handle_risk_warning, etc. (~200 lines)
├── orders.py                # handle_orders_status, handle_status (~200 lines)
├── natural_language.py      # Thin NL adapter: keyword → delegate or LLM follow-up (~100 lines)
└── templates.py             # Template-based handlers (~300 lines)
```

**On lifecycle abstraction:** Rather than a rigid `BaseHandler` base class, use a **composition utility** — a decorator or context manager that wraps the common lifecycle:

```python
# Option A: Decorator
@handler_lifecycle(kind="dashboard", free=True)
async def handle_dashboard(asset, profile, params, *, request_id, request_kind):
    ...  # Only the business logic

# Option B: Context manager
async def handle_dashboard(asset, profile, params):
    async with handler_lifecycle(params, "dashboard") as ctx:
        ...  # Business logic, ctx provides request_id/request_kind
```

Choose after Phase 2 begins — first extract, then abstract. Don't introduce a pattern before seeing what the extracted files look like.

### 3.2 `ChatView.tsx` (2,062 lines) — CRITICAL

**Problems (unchanged from v1):**
- 20+ useState/useRef hooks
- requestCards useMemo = 175-line state machine
- 13 distinct UI sections inline
- 14 helper functions at file bottom
- 7 inline type definitions

**Key correction from v1:** Split not just by UI sections but by **domain state**:

| State domain | Current location | Target |
|-------------|-----------------|--------|
| Session/connection | 6 hooks in ChatView | `useChatConnection.ts` |
| Request traces | 175-line useMemo + expandedTraceIds | `useRequestTraces.ts` |
| Billing | creditsLabel, commandCosts, billingLedger, 3 filters | `useBillingState.ts` |
| Settings/profile | settingsOpen, profileMeta, llmMeta | `useSettingsState.ts` |
| Coin cache | coinCacheRef, switchCountRef, connectTimeoutRef | `useCoinCache.ts` |
| Input/commands | handled in ChatInput already | Keep in ChatInput |

**Target ChatView:** ~200-250 lines — wires hooks to components, no business logic.

### 3.3 `chat.scss` (1,822 lines) — HIGH

**Not just a file split — need to decide styling model:**
- **Chosen approach:** SCSS partials with BEM-style naming, imported via a single entry point
- **NOT:** CSS-in-JS, CSS modules, or utility-first (too much migration risk)
- Component-level partials mirror component directory structure:

```
styles/
├── _vars.scss              # (existing) — tokens, breakpoints
├── _mixins.scss            # (existing) — shared mixins
├── _colors.scss            # (existing)
├── chat-layout.scss        # .rx-chat container grid
├── message-list.scss       # .rx-chat__messages scrolling area
├── request-trace.scss      # .rx-request-trace cards
├── billing-panel.scss      # .rx-billing-*
├── settings-panel.scss     # .rx-settings-*
├── hot-commands.scss        # .rx-hot-commands
├── welcome.scss            # .rx-welcome-*
├── chat.scss               # Entry point: @use all partials
```

### 3.4 `chat/actions.py` (921 lines) — MEDIUM

Split by domain (unchanged from v1):
```
chat/actions/
├── __init__.py              # Imports all modules to trigger registration
├── navigation.py            # show_dashboard, hot_command, set_asset_context
├── quick_actions.py         # qa_sentiment, qa_whale_tracker, etc.
├── setup_actions.py         # confirm_execute, cancel_plan, close_setup
├── position_actions.py      # check_position, move_stop, partial_close
├── template_executor.py     # execute_template
└── trace_actions.py         # show_trace, show_risk_warning, dismiss
```

### 3.5 `widgets/html/base.py` (821 lines) — MEDIUM

**Beyond just extracting CSS:** Need to establish a widget rendering contract.

Current widget rendering is ad-hoc — each widget function takes different args and returns an HTML string. No schema, no validation beyond `validate_widget_payload()`.

**Target:**
```
widgets/html/
├── base.py           # WidgetCard, CardHeader, CardMeta, primitives (~290 lines)
├── styles.py         # _base_styles() CSS string in its own module (~530 lines)
├── contract.py       # WidgetOutput schema: { html, widget_type, asset, metadata }
```

**Widget rendering contract:**
```python
@dataclass
class WidgetOutput:
    html: str
    widget_type: str
    asset: str
    data_source: str  # "live" | "mock" | "cached"
    payload_completeness: float  # 0.0-1.0
```

This makes every widget renderer return a consistent structure, simplifying `send_widget()`, hydration, and debugging.

### 3.6 `chat-client.ts` (562 lines) — MEDIUM

Split into transport, state, and hooks (unchanged from v1):
```
lib/
├── atoms.ts              # Recoil atoms (~70 lines)
├── chat-api.ts           # ChatAPI class (~40 lines)
├── socket-client.ts      # Socket.IO connection, events (~200 lines)
├── hooks/
│   ├── useChatSession.ts
│   ├── useChatMessages.ts
│   ├── useChatInteract.ts
│   └── useChatData.ts
```

---

## 4. File Size Guidelines

Not a hard rule — a signal for review:

| Lines | Action |
|-------|--------|
| 300+ | Check single responsibility — is this doing one thing? |
| 500+ | Almost always needs splitting |
| 800+ | God module — definitely split |

A 400-line file is fine if it's genuinely one cohesive responsibility. A 200-line file is bad if it mixes two unrelated concerns.

---

## 5. Priority Refactoring Roadmap

### Phase 1: Single routing path + command catalog ✅ DONE

**Delivered:**
- `chat/help.py` — single COMMAND_CATALOG (76 lines)
- `chat/command_router.py` — declarative EXPLICIT_ROUTES table (503 lines)
- `app.py` slimmed from 1,001 → 402 lines
- `handle_natural_language` help branch uses shared catalog
- All 709 tests pass, coverage 66.82%

### Phase 2: Session / process / request binding audit (High Impact, High Priority)

**Why before splitting handlers:** If state contracts are broken, splitting handlers will just distribute broken code across more files.

1. **Audit all `session.get()`/`session.set()` call sites** — document every key, its type, and its lifecycle
2. **Define `SessionState` typed wrapper** — property accessors over the dict
3. **Audit request_id propagation** — ensure every handler receives and passes request_id to all downstream calls
4. **Audit asset propagation** — map every place asset is read from session vs received as parameter
5. **Add structured handler context** — `{trace_id, sid, asset, request_id}` in every log line
6. **Consolidate request_state / process_state** — document differences, plan unification

**Deliverables:**
- `SESSION_STATE_AUDIT.md` — key inventory with types and lifecycle
- `chat/session_state.py` gets typed property accessors
- Handler entry/exit logging via shared utility

### Phase 3: Split handlers.py (High Impact, Medium Risk)

1. Extract `state_emitters.py` — pure infrastructure, no business logic deps
2. Extract `hydration.py` — self-contained replay logic
3. Extract `constants.py` — STAGE_LABELS, _EXPANDED_KINDS, _PROCESS_STANDARD
4. Group domain handlers into separate files
5. Reduce `handle_natural_language` to thin LLM-fallback adapter (~100 lines)
6. Introduce handler lifecycle utility (decorator or context manager) after extraction

**Migration strategy:**
- `chat/handlers/__init__.py` re-exports everything → zero import changes needed
- Move one group at a time, run tests after each move
- Keep backward compat: `from chat.handlers import handle_dashboard` still works

### Phase 4: Split ChatView.tsx (High Impact, Medium Risk)

1. Extract types → `types/chat.ts`
2. Extract helpers → `lib/chat-helpers.ts`, `lib/trace-helpers.ts`
3. Extract hooks by domain state:
   - `useRequestTraces` (175-line useMemo → standalone hook)
   - `useBillingState` (4 related useState + processing)
   - `useSettingsState` (profileMeta, llmMeta, settingsOpen)
   - `useCoinCache` (coinCacheRef, switch lifecycle)
4. Extract UI components:
   - `RequestTrace/RequestTraceCard.tsx` (~100 lines)
   - `BillingPanel/BillingPanel.tsx` (~150 lines)
   - `SettingsPanel/SettingsPanel.tsx` (~100 lines)
   - `HotCommands/HotCommands.tsx` (~60 lines)
   - `MessageList/MessageList.tsx` (~100 lines)
5. ChatView becomes thin orchestrator (~200-250 lines)

### Phase 5: Split supporting files (Medium Impact, Low Risk) ✅ DONE

**Delivered:**
- `chat/actions/` package (7 files): helpers, navigation, quick_actions, setup_actions, position_actions, trace_actions, template_executor
- `frontend-vike/src/lib/` split: chat-types.ts, chat-atoms.ts, chat-api.ts, hooks/{useChatSession,useChatMessages,useChatInteract,useChatData}.ts
- `widgets/html/styles.py` — ~530 lines of CSS extracted from base.py
- `widgets/html/contract.py` — `WidgetOutput` dataclass for standardized renderer output
- `chat.scss` → 12 component-aligned SCSS partials
- All 736 tests pass, 67.79% coverage; 33 frontend tests pass; TypeScript compiles clean

### Phase 6: Architecture improvements (Medium Impact, Higher Risk) ✅ DONE

**Delivered:**
- `chat/request_lifecycle.py` — `RequestLifecycle` dataclass with explicit state machine (`accepted → in_progress → done/stopped/failed`), immutable transitions, serialization
- `chat/handlers/state_emitters.py` migrated from raw `session.get()`/`session.set()` to `typed_session` (alias `ts`) — ~20 call sites converted
- `chat/session_state.py` migrated `init_session_services`, `init_agent`, `update_profile` to use `typed_session`
- `send_widget()` and `WidgetBatch.add_widget()` now accept `WidgetOutput` contract objects directly
- `_guard_request_asset()` now prunes `request_asset_map` when it exceeds 200 entries (fixes unbounded growth)
- `tests/unit/` and `tests/integration/` directory reorganization (56 test files classified)
- 34 new Phase 6 tests: `test_request_lifecycle_sm.py` (22 tests), `test_widget_output_contract.py` (12 tests)
- All 1506 tests pass, 68.10% coverage

---

## 6. Contracts (Define Before Splitting)

### 6.1 Command Routing Contract

**Already implemented in Phase 1:**
```python
# chat/command_router.py
@dataclass
class Route:
    handler_name: str
    billing_type: str
    request_kind: str
    is_free: bool = True
    resolve_asset_from_text: bool = False

EXPLICIT_ROUTES: dict[str, Route]  # intent → route
CONTEXT_KIND_MAP: dict[str, str]   # context_intent → request_kind

async def route_command(text, profile, asset, *, request_id) -> None
```

### 6.2 Handler Contract (Define in Phase 3)

Every handler MUST:
```
Input:  (asset: Asset, profile: UserProfile, params: dict)
        params always contains __request_id, __request_kind, __asset_symbol
Lifecycle:
        1. Extract request_id, request_kind from params
        2. Send initial request_state (progress=N)
        3. Do business logic
        4. Send final request_state (status="done", progress=100)
Output: None (communicates via message bus)
Errors: Let exception propagate; lifecycle utility logs and sends error state
```

### 6.3 Widget Rendering Contract (Define in Phase 5)

```python
def render_*_html(payload, *, include_styles=False) -> str:
    """Every widget renderer follows this signature."""
    # Input:  validated payload (Pydantic model or dict)
    # Output: HTML string
    # Styles: include_styles=True only for first widget in sequence
```

### 6.4 Process State Contract (Define in Phase 6)

```python
@dataclass
class RequestLifecycle:
    request_id: str
    request_kind: str
    asset_symbol: str
    status: Literal["accepted", "in_progress", "done", "stopped", "failed"]
    progress: int  # 0-100
    stages: list[str]
    current_stage: str
    created_at: datetime
    updated_at: datetime
```

### 6.5 Session State Contract (Define in Phase 2)

```python
# Typed property accessors over the raw dict
class SessionState:
    @property
    def asset(self) -> Asset | None: ...
    @property
    def profile(self) -> UserProfile | None: ...
    @property
    def flow_state(self) -> dict: ...
    @property
    def trade_setups(self) -> dict[str, dict]: ...
    @property
    def positions(self) -> dict[str, Any]: ...
    # ... every key is documented with type and lifecycle
```

---

## 7. Architecture Diagrams

### Current (Post-Phase 1)
```
app.py (FastAPI + Socket.IO lifecycle)
    ↓
chat/command_router.py (declarative routing)     ← NEW
    ↓
chat/intent_router.py (intent resolution)
    ↓
chat/handlers.py (ALL handlers + state + hydration + NL)   ← STILL GOD MODULE
    ↓
chat/actions.py (ALL action callbacks)
    ↓
chat/session_adapter.py → session.get/set (global mutable state)
    ↓
chat/session_state.py (init, save/restore, globals)
    ↓
chat/coin_session.py / CoinSession (per-coin state)
```

### Target (Post-Phase 6)
```
app.py (FastAPI bootstrap only, ~150 lines)
    ↓
chat/socketio_events.py (socket lifecycle)
    ↓
chat/command_router.py (declarative routing — DONE)
    ↓
chat/intent_router.py (intent resolution — existing, good)
    ↓
chat/handlers/ (domain-grouped, ~12 files × 150-300 lines)
    ├── dashboard.py
    ├── analysis.py
    ├── trade.py
    ├── market_data.py
    ├── portfolio.py
    ├── orders.py
    ├── natural_language.py (thin LLM adapter)
    ├── templates.py
    ├── state_emitters.py (infrastructure)
    ├── hydration.py (infrastructure)
    └── lifecycle.py (decorator/utility)
    ↓
chat/session_state.py → SessionState typed wrapper
    ↓
chat/coin_session.py / CoinSession (per-coin state — unchanged)
    ↓
widgets/html/ (with WidgetOutput contract)
```

Direction of dependency is **always downward**. No circular imports.

---

## 8. Practical Deliverables Checklist

### Per-Phase Deliverables

| Phase | Code Deliverables | Documentation | Smoke Tests |
|-------|------------------|---------------|-------------|
| 1 ✅ | `chat/help.py`, `chat/command_router.py`, app.py slim | This audit | 709 tests green |
| 2 | `SessionState` wrapper, handler context utility | `SESSION_STATE_AUDIT.md` | All tests + manual coin switch |
| 3 | `chat/handlers/` package (12 files) | Updated imports doc | All tests + each handler manually |
| 4 | ChatView split (10+ files) | Component map | Vitest + manual chat flow |
| 5 ✅ | actions/, chat-client split, SCSS split, widget contract | This audit updated | 736 tests green, 33 vitest green |
| 6 ✅ | `RequestLifecycle` state machine, `typed_session` migration, `WidgetOutput` enforcement, test reorg | This audit updated | 1506 tests green, 68.10% coverage |

### Risk Mitigation Per Phase

- **Phase 2:** No file moves — only additive typed wrapper. Zero breakage risk.
- **Phase 3:** `__init__.py` re-exports maintain backward compat. Move one file at a time.
- **Phase 4:** Frontend-only. Ship behind feature flag if needed.
- **Phase 5:** Independent pieces — actions, SCSS, widgets can ship separately.
- **Phase 6:** Biggest risk. Plan explicit migration steps, never remove old API until new one has 100% coverage.
