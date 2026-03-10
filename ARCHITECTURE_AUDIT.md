# Architecture Audit & Refactoring Plan

**Date:** 2026-03-10
**Scope:** Full codebase audit — maintainability, debuggability, scalability, team collaboration

---

## 1. Executive Summary

The project has **~79,000 lines** across ~200 source files. The architecture has grown organically and accumulated significant technical debt in several key files. The main pain points:

| File | Lines | Problem |
|------|-------|---------|
| `chat/handlers.py` | 3,054 | God module — 30+ handler functions, state management, widget rendering, NL parsing |
| `ChatView.tsx` | 2,062 | God component — 20+ `useState`, 10+ `useMemo`, inline rendering, helper functions |
| `chat.scss` | 1,822 | Monolithic stylesheet — all widget/chat styles in one file |
| `app.py` | 1,001 | Dual responsibility — FastAPI bootstrap + full command routing (~450 lines) |
| `chat/actions.py` | 921 | Flat action handlers — 25+ functions without grouping by domain |
| `widgets/html/base.py` | 821 | Base primitives + 300 lines of CSS string — mixed concerns |
| `chat-client.ts` | 562 | State management + WebSocket logic + React hooks in one file |

---

## 2. Detailed Analysis by File

### 2.1 `chat/handlers.py` (3,054 lines) — CRITICAL

**Current structure:**
```
Lines 1-60:     Imports (57 lines — very heavy)
Lines 62-160:   Hydration/state replay helpers (5 functions)
Lines 162-210:  Stage labels, constants
Lines 211-260:  send_widget() + asset guard
Lines 293-580:  send_request_state(), send_process_state() — progress tracking (280 lines)
Lines 582-835:  send_flow_state(), send_pipeline_summary(), helper functions
Lines 835-970:  State emitters: send_credits_state, send_asset_state, send_setup_state, etc.
Lines 973-1015: WidgetBatch class, check_credits
Lines 1018-1730: Individual widget handlers (handle_sentiment, handle_whale_tracker, etc.) — 712 lines
Lines 1736-1875: handle_dashboard — 140 lines, complex pipeline orchestration
Lines 1877-2213: handle_analyze, handle_trade_plan — trade plan is 155 lines
Lines 2214-2487: handle_natural_language — 274 lines (!) of keyword matching and delegation
Lines 2488-3054: Template handlers (handle_profiling, handle_quick_research, etc.)
```

**Problems:**
1. **30+ public functions** — impossible to navigate; no single person can hold mental model
2. **Mixed abstraction levels** — low-level socket state emitters sit next to high-level business flows
3. **`handle_natural_language`** (274 lines) — a giant if/elif chain reimplementing intent routing that already exists in `intent_router.py` and `app.py._route_command`
4. **Duplicate command catalog** — the help commands list appears in 3 places (`_send_help_message` in app.py, `handle_natural_language` in handlers.py, and help logic in _route_command)
5. **State emitters** (send_request_state, send_process_state, etc.) are infrastructure concerns mixed with business logic
6. **Every handler** follows the same pattern: get request meta → send progress → fetch data → render widget → send widget → LLM summary → send done — this is screaming for a base class or decorator

**Proposed refactoring:**

```
chat/
├── handlers/
│   ├── __init__.py              # Re-exports for backward compatibility
│   ├── base.py                  # BaseHandler class with common pattern
│   ├── state_emitters.py        # send_request_state, send_process_state, etc. (~300 lines)
│   ├── hydration.py             # send_full_hydration, send_coin_state_replay (~100 lines)
│   ├── dashboard.py             # handle_dashboard (~150 lines)
│   ├── analysis.py              # handle_analyze, handle_btc_analysis (~200 lines)
│   ├── trade.py                 # handle_trade_plan, handle_trade_ideas (~300 lines)
│   ├── market_data.py           # handle_sentiment, handle_whale_tracker, etc. (~400 lines)
│   ├── portfolio.py             # handle_portfolio_analysis, handle_risk_warning, etc. (~200 lines)
│   ├── orders.py                # handle_orders_status, handle_status (~200 lines)
│   ├── natural_language.py      # handle_natural_language (~280 lines)
│   ├── templates.py             # Template-based handlers (~300 lines)
│   └── constants.py             # STAGE_LABELS, _EXPANDED_KINDS (~50 lines)
```

**BaseHandler pattern:**
```python
class BaseHandler:
    """Eliminates the repeated pattern in every handler."""

    async def execute(self, asset: Asset, profile: UserProfile, params: dict):
        request_id, request_kind = _request_meta(params, self.kind)
        await self.on_start(request_id, request_kind)
        try:
            result = await self.handle(asset, profile, params, request_id, request_kind)
            await self.on_complete(request_id, request_kind)
            return result
        except Exception as exc:
            await self.on_error(request_id, request_kind, exc)
            raise
```

---

### 2.2 `frontend-vike/src/components/ChatView.tsx` (2,062 lines) — CRITICAL

**Current structure:**
```
Lines 1-30:      Imports
Lines 31-150:    7 interfaces + constants (types defined inline, not in a types file)
Lines 152-248:   ChatView component starts — 20+ useState/useRef hooks
Lines 250-340:   Connection lifecycle, message helpers
Lines 340-514:   requestCards useMemo — 175 lines (!) of complex event processing
Lines 516-600:   Various useEffect hooks
Lines 600-690:   renderActiveTrace — inline JSX rendering function (90 lines)
Lines 690-730:   renderBottomLiveIndicator, restartCommandForRequestKind
Lines 733-800:   stateEvents processing useEffect (70 lines)
Lines 800-1100:  handleSend, handleTokenSwitch, session persistence, hotCommands
Lines 1100-1750: JSX return — 650 lines of inline rendering
Lines 1788-2062: 10 standalone helper functions (flattenMessages, collectStateEvents, etc.)
```

**Problems:**
1. **20+ state variables** in one component — unmanageable
2. **requestCards useMemo** (175 lines) — this is a full state machine, not a memo
3. **Inline render functions** — renderActiveTrace, renderBottomLiveIndicator should be components
4. **650 lines of JSX** — sidebar rendering, billing panel, settings panel, message list, input
5. **Helper functions at bottom** (flattenMessages, collectStateEvents, etc.) belong in utility files
6. **Types defined inline** instead of in a shared types file
7. **No separation** between state management and presentation

**Proposed refactoring:**

```
frontend-vike/src/
├── types/
│   ├── chat.ts                    # RequestTraceCard, StateEvent, SavedSession, etc.
│   ├── billing.ts                 # BillingLedgerItem, etc.
│   └── index.ts                   # Re-exports
├── hooks/
│   ├── useWidgetAction.ts         # (existing)
│   ├── useCoinCache.ts            # Coin cache management logic
│   ├── useRequestTraces.ts        # requestCards computation (175 lines → standalone hook)
│   ├── useStateEvents.ts          # stateEvents processing + credits/profile/llm extraction
│   ├── useTokenSwitch.ts          # Token switching lifecycle
│   ├── useSessionPersistence.ts   # localStorage save/restore logic
│   └── useChatConnection.ts       # Connect/disconnect/reconnect logic
├── components/
│   ├── ChatView.tsx               # Slim orchestrator (~200-300 lines)
│   ├── ChatInput.tsx              # (existing)
│   ├── MessageBubble.tsx          # (existing)
│   ├── Sidebar.tsx                # (existing)
│   ├── RequestTrace/
│   │   ├── RequestTraceCard.tsx   # Active trace rendering (~100 lines)
│   │   ├── LiveIndicator.tsx      # Bottom live indicator
│   │   └── index.ts
│   ├── BillingPanel/
│   │   ├── BillingPanel.tsx       # Billing panel UI (~150 lines)
│   │   ├── BillingFilters.tsx     # Filter controls
│   │   └── index.ts
│   ├── SettingsPanel/
│   │   ├── SettingsPanel.tsx      # Settings/profile panel (~100 lines)
│   │   └── index.ts
│   ├── HotCommands/
│   │   ├── HotCommands.tsx        # Hot command chips
│   │   └── index.ts
│   └── MessageList/
│       ├── MessageList.tsx        # Scrollable message area
│       └── index.ts
├── lib/
│   ├── chat-helpers.ts            # flattenMessages, collectStateEvents, etc.
│   ├── trace-helpers.ts           # deriveTaskHeader, compactStatusFromStage, etc.
│   └── ...
```

**Key principle:** ChatView should be a **thin orchestrator** that wires hooks to components. Each visual section becomes its own component; each complex computation becomes its own hook.

---

### 2.3 `app.py` (1,001 lines) — HIGH

**Current structure:**
```
Lines 1-84:      Imports + FastAPI setup
Lines 85-200:    HTTP endpoints + Socket.IO setup
Lines 200-290:   Helpers (_log_intent_decision, _asset_from_text, _send_help_message)
Lines 295-510:   Socket.IO events (on_connect, on_disconnect, on_client_message — 215 lines)
Lines 515-975:   _route_command() — 460 lines (!) of if/elif intent routing
Lines 977-1001:  Shutdown handler
```

**Problems:**
1. **`_route_command` is 460 lines** — a giant if/elif chain mapping intents to handlers. This is essentially a routing table expressed as imperative code
2. **Duplicate routing** — `_route_command` in app.py and `handle_natural_language` in handlers.py both do intent→handler routing
3. **_send_help_message** duplicates the command catalog that also exists in handlers.py
4. **Socket.IO event handlers** are mixed with HTTP endpoints

**Proposed refactoring:**

```
app.py                  → ~150 lines (FastAPI app, middleware, health, static files)
chat/
├── socketio_events.py  → Socket.IO on_connect/disconnect/message handlers (~200 lines)
├── command_router.py   → Declarative routing table replacing _route_command (~150 lines)
├── help.py             → Single source of truth for command catalog (~50 lines)
```

**Declarative routing:**
```python
# chat/command_router.py
COMMAND_ROUTES = {
    "help":          Route(handler=send_help_message, billing="free", task="help"),
    "dashboard":     Route(handler=handle_dashboard,  billing="free", task="dashboard"),
    "analyze":       Route(handler=handle_btc_analysis, billing="analyze", task="analyze"),
    "snapshot":      Route(handler=handle_analyze,    billing="analyze", task="snapshot"),
    "trade_plan":    Route(handler=handle_trade_plan, billing="trade_plan", task="trade_plan"),
    "status":        Route(handler=handle_status,     billing="free", task="status"),
    "orders":        Route(handler=handle_orders_status, billing="free", task="orders"),
    # ... etc
}

async def route_command(text: str, profile: UserProfile, asset: Asset, request_id: str):
    intent = resolve_explicit_intent(text)
    route = COMMAND_ROUTES.get(intent)
    if route:
        await route.execute(profile, asset, request_id)
        return
    # template matching, natural language fallback...
```

This replaces 460 lines of repetitive if/elif with a ~30-line routing table.

---

### 2.4 `chat/actions.py` (921 lines) — MEDIUM

**Current structure:**
- 25+ action handlers registered via `@registry.register("action_name")`
- Each handler: 20-80 lines
- All in one flat file

**Problems:**
1. Actions span multiple domains: trading (confirm_execute, cancel_plan), navigation (show_dashboard, hot_command), position management (move_stop, partial_close)
2. No grouping — hard to find related actions

**Proposed refactoring:**
```
chat/actions/
├── __init__.py              # Imports all modules to trigger registration
├── registry.py              # ActionRegistry class (move from action_registry.py)
├── navigation.py            # show_dashboard, hot_command, set_asset_context
├── quick_actions.py         # qa_sentiment, qa_whale_tracker, etc.
├── setup_actions.py         # confirm_execute, cancel_plan, close_setup, generate_setup
├── position_actions.py      # check_position, move_stop, partial_close, cancel_position
├── template_executor.py     # execute_template, _execute_template
└── trace_actions.py         # show_trace, show_risk_warning, dismiss
```

---

### 2.5 `widgets/html/base.py` (821 lines) — MEDIUM

**Current structure:**
```
Lines 1-22:      Imports
Lines 23-150:    CardHeader, CardMeta, WidgetCard classes
Lines 152-270:   Utility functions (gauge_bar, split_bar, stat_row, kv_grid, etc.)
Lines 270-290:   Escaping functions (_esc, _esc_attr)
Lines 290-821:   _base_styles() — **530 lines of CSS as a Python string**
```

**Problems:**
1. **530 lines of CSS inside a Python function** — impossible to lint, no syntax highlighting, no IDE support
2. Card classes and utility functions are fine, but CSS should be separate

**Proposed refactoring:**
```
widgets/html/
├── base.py           # WidgetCard, CardHeader, CardMeta, utility functions (~290 lines)
├── styles.css        # Base CSS extracted from Python string (530 lines)
├── style_loader.py   # Reads styles.css and caches it (~30 lines)
```

Alternative (if CSS must be inlined in HTML widgets): keep as Python string but move to a dedicated `widgets/html/styles.py` file.

---

### 2.6 `chat-client.ts` (562 lines) — MEDIUM

**Current structure:**
- Recoil atoms (15+ atoms)
- `ChatAPI` class (HTTP client)
- `useChatSession()` hook — 210 lines including full Socket.IO connection logic
- `useChatMessages()` hook
- `useChatInteract()` hook
- `useChatData()` hook

**Problems:**
1. Socket.IO connection logic is buried inside a React hook
2. Atoms, API client, and hooks all in one file
3. Hard to test socket logic independently

**Proposed refactoring:**
```
lib/
├── atoms.ts              # All Recoil atoms (~70 lines)
├── chat-api.ts           # ChatAPI class (~40 lines)
├── socket-client.ts      # Socket.IO connection, event handling (~200 lines)
├── hooks/
│   ├── useChatSession.ts # Session management hook (~80 lines)
│   ├── useChatMessages.ts
│   ├── useChatInteract.ts
│   └── useChatData.ts
```

---

### 2.7 `chat.scss` (1,822 lines) — MEDIUM

**Problems:**
1. All styles in one file — chat layout, message bubbles, request traces, widgets, sidebar, billing panel, settings, onboarding
2. Hard to find styles for a specific component

**Proposed refactoring:** Split by component to match the component structure:
```
styles/
├── chat-layout.scss      # Overall chat container layout
├── message-list.scss     # Message list scrolling area
├── request-trace.scss    # Process state cards
├── billing-panel.scss    # Billing panel
├── settings-panel.scss   # Settings panel
├── hot-commands.scss     # Hot command chips
├── welcome.scss          # Welcome/onboarding
├── chat.scss             # Imports all of the above (entry point)
```

---

## 3. Cross-Cutting Issues

### 3.1 Duplicate Intent Routing (CRITICAL)

Intent routing happens in **three places**:
1. `app.py:_route_command()` — explicit intent + context intent → handler (460 lines)
2. `chat/handlers.py:handle_natural_language()` — keyword matching → handler (274 lines)
3. `chat/intent_router.py` — the actual intent resolution logic

**Fix:** Single routing path: `intent_router.py` resolves intent → declarative `command_router.py` dispatches → handler executes. Remove routing from both `app.py` and `handle_natural_language`.

### 3.2 Command Catalog Duplication

The list of commands (`Dashboard`, `Market Mood`, `Show Whales`, etc.) with descriptions and costs appears in:
1. `app.py:_send_help_message()` (lines 240-263)
2. `chat/handlers.py:handle_natural_language()` (lines 2286-2309)
3. Implicitly in `_route_command()` via if/elif branches

**Fix:** Single `COMMAND_CATALOG` constant (or function) in one place, used by help, routing, and frontend hot commands.

### 3.3 State Management Patterns

**Backend:** Session state is managed through a thread-local-like `session` adapter (`chat/session_adapter.py`) with `get`/`set` methods — essentially a global mutable dict. This is fragile for concurrent requests.

**Frontend:** 20+ `useState` in ChatView + Recoil atoms = split state that's hard to reason about.

**Recommendation:**
- Backend: Consider moving toward explicit state passing in function signatures rather than global `session.get()`/`session.set()`
- Frontend: Consolidate related state into custom hooks (e.g., `useBillingState()` instead of 4 separate `useState` for billing)

### 3.4 Test Organization

Tests (60+ files, ~8,000+ lines) are flat in `tests/`. Consider:
```
tests/
├── unit/
│   ├── handlers/
│   ├── actions/
│   ├── widgets/
│   └── ...
├── integration/
│   ├── test_socketio_integration.py
│   └── test_live_e2e_scenarios.py
└── conftest.py
```

---

## 4. Priority Refactoring Roadmap

### Phase 1: Extract routing (High Impact, Low Risk)
1. Create `chat/command_router.py` with declarative routing table
2. Create `chat/help.py` with single COMMAND_CATALOG
3. Replace `_route_command()` in app.py (460 lines → ~30 lines)
4. Simplify `handle_natural_language` — remove duplicate intent handling
5. **Impact:** Eliminates ~600 lines of duplication, single source of truth for commands

### Phase 2: Split handlers.py (High Impact, Medium Risk)
1. Create `chat/handlers/` package
2. Extract state emitters → `state_emitters.py`
3. Extract hydration → `hydration.py`
4. Group handlers by domain (dashboard, analysis, trade, market_data, etc.)
5. Introduce BaseHandler to deduplicate the repeated request lifecycle pattern
6. **Impact:** 3,054 → ~12 files of 100-300 lines each

### Phase 3: Split ChatView.tsx (High Impact, Medium Risk)
1. Extract types to `types/chat.ts`
2. Extract helper functions to `lib/chat-helpers.ts` and `lib/trace-helpers.ts`
3. Extract custom hooks: `useRequestTraces`, `useStateEvents`, `useTokenSwitch`
4. Extract UI components: RequestTraceCard, BillingPanel, SettingsPanel, HotCommands
5. **Impact:** 2,062 → ChatView ~250 lines + 8-10 focused files

### Phase 4: Split supporting files (Medium Impact, Low Risk)
1. Split `chat/actions.py` → `chat/actions/` package
2. Split `chat-client.ts` → atoms, socket, hooks
3. Extract CSS from `widgets/html/base.py` → separate file
4. Split `chat.scss` by component
5. **Impact:** Each file becomes focused and navigable

### Phase 5: Architecture improvements (Medium Impact, Higher Risk)
1. Replace global `session.get()`/`session.set()` with explicit state passing where possible
2. Introduce typing protocols for handler contracts
3. Add structured logging context managers
4. Reorganize tests into unit/integration

---

## 5. File Size Targets After Refactoring

| Current File | Current Lines | Target | Max Lines |
|---|---|---|---|
| `chat/handlers.py` | 3,054 | Split into 12 files | 300 each |
| `ChatView.tsx` | 2,062 | Split into 10+ files | 250 main, 100-150 each |
| `chat.scss` | 1,822 | Split into 8 files | 200-300 each |
| `app.py` | 1,001 | Slim down | 150 |
| `chat/actions.py` | 921 | Split into 7 files | 150 each |
| `widgets/html/base.py` | 821 | Extract CSS | 290 (Python only) |
| `chat-client.ts` | 562 | Split into 6 files | 100-200 each |

**Rule of thumb:** No source file should exceed **300 lines**. If it does, it has multiple responsibilities.

---

## 6. Quick Wins (Can Do Today)

1. **Extract COMMAND_CATALOG** to `chat/help.py` — used in 3 places, takes 30 minutes
2. **Move helper functions** from bottom of ChatView.tsx to `lib/chat-helpers.ts` — pure functions, zero risk
3. **Extract types** from ChatView.tsx to `types/chat.ts` — zero behavioral change
4. **Move CSS string** from `widgets/html/base.py` to `widgets/html/styles.py` — trivial
5. **Extract state emitters** from handlers.py to `chat/handlers/state_emitters.py` — they have no business logic dependencies

---

## 7. Architecture Diagram (Current vs Target)

### Current (Spaghetti)
```
app.py (routing + socket + http)
    ↓
handlers.py (ALL handlers + state + hydration + NL)
    ↓
actions.py (ALL action callbacks)
    ↓
session_state.py (global mutable state)
```

### Target (Layered)
```
app.py (FastAPI bootstrap only)
    ↓
socketio_events.py (socket lifecycle)
    ↓
command_router.py (declarative routing table)
    ↓
handlers/ (domain-grouped handlers)
    ├── dashboard.py
    ├── analysis.py
    ├── trade.py
    └── ...
    ↓
state_emitters.py (progress/state infrastructure)
    ↓
session_state.py (state management)
```

Each layer has a **single direction of dependency** — no circular imports, no upward calls.
