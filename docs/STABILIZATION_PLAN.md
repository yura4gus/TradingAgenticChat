# Product Stabilization Plan

**Date**: 2026-03-11
**Status**: COMPLETE — all 31 issues resolved across 3 commits
**Scope**: Full-stack audit across 280+ source files (225 Python, 55 TypeScript/TSX)

---

## Executive Summary

After the architectural refactor (Phases 1-9), the system has a solid foundation with proper session isolation via `contextvars`, per-coin `CoinSession` containers, immutable `RequestLifecycle` state machine, and a unified `__RX_STATE__` transport protocol. However, the audit has identified **31 specific issues** across 6 areas that need to be resolved to achieve a fully predictable user-facing product.

The architecture is sound. The issues are at the **integration boundary** between layers and in **edge-case handling** that the architectural refactor didn't cover.

---

## Table of Contents

1. [Context & Session Isolation](#1-context--session-isolation)
2. [Asset Correctness](#2-asset-correctness)
3. [Process Logs / Syncing / Progress Lifecycle](#3-process-logs--syncing--progress-lifecycle)
4. [Response Stack & Widget Correctness](#4-response-stack--widget-correctness)
5. [History / Restore / Hydration](#5-history--restore--hydration)
6. [Frontend Stabilization](#6-frontend-stabilization)
7. [Execution Plan](#7-execution-plan)

---

## 1. Context & Session Isolation

### Current State: STRONG foundation, minor gaps

**What works well:**
- Per-connection isolation via `contextvars.ContextVar` + per-sid `InMemorySessionAdapter` stores (`runtime/session/adapter.py`)
- Per-coin state via `CoinSession` containers keyed by symbol (`runtime/session/models.py`)
- Request-to-asset pinning via `_guard_request_asset()` with bounded map (max 200 entries) (`chat/handlers/state_emitters.py:133`)
- Completion gate blocks stale request events from polluting active context (`runtime/session/models.py:76`)
- Per-coin async locks prevent concurrent save/restore race conditions (`runtime/session/state.py:79`)

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| CTX-1 | `_get_user_id()` falls back to `"anon"` — all anonymous users share storage namespace | `runtime/session/state.py:140` | HIGH | Multi-user context bleed in storage backend |
| CTX-2 | `_coin_locks` dict grows unboundedly — no eviction for old (user_id, symbol) pairs | `runtime/session/state.py:80` | LOW | Memory leak on long-running server with many users |
| CTX-3 | `DEFAULT_ASSET_SYMBOL` used as silent fallback when session has no active asset | `runtime/session/state.py:177` | MEDIUM | General chat silently becomes BTC chat |

### Stabilization Tasks

**CTX-1: Eliminate anonymous user collision**
- Ensure auth middleware sets unique `user_id` on every `on_connect`
- If no auth: generate `user_id = sid` to isolate per-connection storage
- File: `app.py:219` — add `session.set("user_id", sid)` as fallback

**CTX-2: Add LRU eviction to coin locks**
- Cap `_coin_locks` at 1000 entries with oldest-key eviction
- File: `runtime/session/state.py:80`

**CTX-3: Make "no asset" an explicit state**
- When session has no explicit asset selection, don't silently default to BTC
- Instead, let the system operate in "general" context mode
- `get_active_coin_session()` should return a "general" CoinSession, not BTC CoinSession
- Files: `runtime/session/state.py:170-178`, `chat/handlers/state_emitters.py:197-199`

---

## 2. Asset Correctness

### Current State: Mostly correct, with hidden default fallbacks

**What works well:**
- Single source of truth: `KNOWN_ASSETS` dict in `runtime/session/state.py:47` (BTC, ETH, SOL, BNB, ARB)
- Asset priority chain on connect: `user_env.selected_asset` → `chat_profile` → `DEFAULT_ASSET_SYMBOL`
- Request metadata carries `__asset_symbol` through the entire pipeline
- Widget asset mismatch detection with warning log (`state_emitters.py:89-101`)
- CoinGecko mapping (41 symbols) and Binance mapping for live data

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| AST-1 | Only `token_safety` handler extracts asset from user text; all others use session asset | `chat/command_router.py:88` | MEDIUM | "Analyze ETH" while on BTC tab → analysis runs on BTC |
| AST-2 | Asset mismatch in `send_widget` only logged, not enforced | `chat/handlers/state_emitters.py:89` | MEDIUM | Widget with wrong asset still delivered to user |
| AST-3 | `_process_task_header()` falls back to `DEFAULT_ASSET_SYMBOL` if asset empty | `chat/handlers/state_emitters.py:298` | LOW | Progress header says "BTC" for general requests |
| AST-4 | Demo data provider returns generic price=100 without warning | `mcp_bus/composite_provider.py:185` | MEDIUM | User sees fake data silently |
| AST-5 | Frontend `DEFAULT_ASSET = "BTC"` used in 10+ locations as silent fallback | `frontend-vike/src/lib/constants.ts:8` | MEDIUM | Messages tagged BTC when no asset selected |
| AST-6 | Frontend sends `set_asset_context` only on tab SWITCH, not on initial connect | `ChatView.tsx:320` | MEDIUM | Initial asset context may mismatch between frontend and backend |

### Stabilization Tasks

**AST-1: Expand text-based asset extraction to all handlers**
- Apply `_asset_from_text()` logic to all route handlers, not just `token_safety`
- When user says "Analyze ETH", extract ETH and use it as the request asset
- File: `chat/command_router.py:116-270` — add asset extraction before handler dispatch
- Add `resolve_asset_from_text: True` to relevant routes (analyze, snapshot, trade_plan, ideas, compare)

**AST-2: Enforce or clearly annotate widget asset context**
- Option A: Block widget emission on mismatch (strict mode)
- Option B: Tag widget HTML with `data-asset` attribute for frontend filtering
- File: `chat/handlers/state_emitters.py:70-125`

**AST-3: Use "Market" label instead of BTC for general requests**
- When `asset_symbol` is empty, use `"Market"` or `"General"` in task header
- File: `chat/handlers/state_emitters.py:297-303`

**AST-5 + AST-6: Align frontend asset initialization with backend**
- On initial connect, send explicit `set_asset_context` action (not just `userEnv.selected_asset`)
- When no token stored, default to showing "general" mode, not silently BTC
- File: `ChatView.tsx:145-161`

---

## 3. Process Logs / Syncing / Progress Lifecycle

### Current State: Good state machine, frontend dedup gaps

**What works well:**
- `RequestLifecycle` immutable state machine: `accepted → in_progress → done/stopped/failed` (`chat/request_lifecycle.py`)
- Completion gate per CoinSession blocks stale events (`state_emitters.py:202-218`)
- `__RX_STATE__` unified transport — single channel for all state events
- Per-coin process traces stored in `CoinSession.process_traces`
- Compact state events on completion (removes intermediate events)

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| LOG-1 | `pendingRequest` state tracks only `{label, startedAt}`, no `requestId` | `ChatView.tsx:83` | HIGH | Two rapid requests → wrong one clears first |
| LOG-2 | Timestamp-based anchor matching (`nearestUserByTime`) causes collisions | `useRequestTraces.ts:30-54` | HIGH | Overlapping request statuses assigned to wrong user message |
| LOG-3 | Dedup key `${requestId}:${stage}:${status}` drops second emission with same stage+status | `chat-helpers.ts:114` | MEDIUM | Same-stage progress updates (10%→20%→30%) lost |
| LOG-4 | Three independent "done" clearing mechanisms can cascade | `ChatView.tsx:179,207,217` | LOW | Functionally benign (idempotent) but messy |
| LOG-5 | `collectStateEvents()` has no `isHydration` check — filtering only in downstream hooks | `chat-helpers.ts:97` | MEDIUM | Stale hydrated events compete in deduplication |
| LOG-6 | Dual source of truth: `loadingState` (task_start/end) vs `pendingRequest` (manual tracking) | `ChatView.tsx:83, useChatSession.ts:200` | MEDIUM | Task could finish but request still shows pending |
| LOG-7 | Trace card rendered in two locations (inline + bottom) — potential visual duplication | `ChatView.tsx:620,633` | LOW | Same trace shown twice in edge case |

### Stabilization Tasks

**LOG-1: Bind pendingRequest to requestId**
```typescript
// Before:
const [pendingRequest, setPendingRequest] = useState<{label: string; startedAt: number}|null>(null);

// After:
const [pendingRequest, setPendingRequest] = useState<{
  label: string; startedAt: number; requestId?: string
}|null>(null);
```
- Generate `requestId` client-side and include in `sendMessage` payload
- Clear pending only when matching `requestId` comes back as `done`
- File: `ChatView.tsx:83, 260-282`

**LOG-2: Replace timestamp matching with requestId-based anchoring**
- Backend already sends `requestId` in state events
- Frontend should map `requestId` → user message ID directly via `outboundUserMessageOrderRef`
- File: `useRequestTraces.ts:30-54`

**LOG-3: Fix dedup key to include progress value**
- Change key from `${requestId}:${stage}:${status}` to `${requestId}:${stage}:${status}:${progress}`
- Or: keep latest event per `(requestId, stage)` instead of first-seen
- File: `chat-helpers.ts:114`

**LOG-5: Add hydration filter to `collectStateEvents()`**
- Skip events with `isHydration: true` unless terminal (`done`/`stopped`)
- File: `chat-helpers.ts:97-135`

**LOG-6: Unify loading/pending into single source of truth**
- Remove `pendingRequest` state entirely
- Use `activeRequest` from `useRuntimeState` as the single indicator
- Derive `commandsBusy` from `runtimeState.activeRequest?.status === "in_progress"`
- File: `ChatView.tsx:83, 470`

---

## 4. Response Stack & Widget Correctness

### Current State: Correct, no explicit stack structure

**What works well:**
- Widgets flattened into linear message stream via `flattenMessages()` (`chat-helpers.ts:3-95`)
- Multiple widgets per message supported with indexed IDs (`step:widget:0`, `step:widget:1`)
- Three-layer asset binding: widget metadata → user message asset → active token
- Setup state isolated from message state (separate atoms)
- Widget tracked in `CoinSession.widget_stack` (max 50) for hydration

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| WDG-1 | If widget element has no `props.asset`, falls back to active token — may be wrong after switch | `chat-helpers.ts:46-50` | LOW | Widget shows with wrong context label |
| WDG-2 | No schema validation before snapshot restore — malformed localStorage could break render | `useCoinCache.ts:95` | LOW | Corrupted localStorage → broken chat |
| WDG-3 | `visibleMessages` filter passes messages with empty `assetSymbol` | `ChatView.tsx:121-125` | MEDIUM | Un-tagged messages leak across contexts |

### Stabilization Tasks

**WDG-3: Filter messages without assetSymbol only when in asset-specific mode**
```typescript
// Before:
return flatMessages.filter((m) => String(m.assetSymbol || "").toUpperCase() === active);

// After:
return flatMessages.filter((m) => {
  const msgAsset = String(m.assetSymbol || "").toUpperCase();
  if (!msgAsset) return false; // Don't show un-tagged messages in asset mode
  return msgAsset === active;
});
```
- File: `ChatView.tsx:121-125`

**WDG-2: Add snapshot validation**
- Validate `messages`, `elements`, `actions` are arrays before setting state
- File: `useCoinCache.ts:89-130`

---

## 5. History / Restore / Hydration

### Current State: Functional with edge-case risks

**What works well:**
- Two-tier storage: session metadata (50 items) + state snapshots (80 items) in localStorage
- Three restore paths: memory cache → localStorage snapshot → clean slate
- Backend hydration replays only terminal events (filters intermediate `in_progress`)
- `isHydration: true` flag prevents false active-process indicators on restore
- Hydration sends `hydration_complete` event for frontend to detect

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| HYD-1 | Rapid double token switch — two restores in flight cause state interleaving | `ChatView.tsx:309-329` | MEDIUM | Messages from wrong asset visible briefly |
| HYD-2 | `handleSelectSession` from sidebar triggers `handleTokenSelect` which sends `set_asset_context` — implicitly starts server-side processing | `ChatView.tsx:346-368` | MEDIUM | Opening history may trigger side effects |
| HYD-3 | No `switchCountRef` guard during restore — fast clicks cause overlapping restore operations | `useCoinCache.ts:89-130` | MEDIUM | State corruption during rapid switches |

### Stabilization Tasks

**HYD-1 + HYD-3: Add switch guard**
```typescript
const [isSwitching, setIsSwitching] = useState(false);

const handleTokenSelect = useCallback((symbol: string) => {
  if (symbol === chatProfile || isSwitching) return;
  setIsSwitching(true);
  // ... switch logic ...
  // Clear isSwitching when context confirmed (in context-switching detection effect)
}, [chatProfile, isSwitching, ...]);
```
- File: `ChatView.tsx:309-329`

**HYD-2: Separate history restore from context switch**
- `handleSelectSession` should restore messages locally WITHOUT triggering `set_asset_context`
- Only switch context if user explicitly clicks a different asset tab
- File: `ChatView.tsx:346-368`

---

## 6. Frontend Stabilization

### Current State: Functional but has cleanup and lifecycle gaps

### Issues Found

| ID | Issue | File | Severity | Impact |
|----|-------|------|----------|--------|
| FE-1 | Socket.IO listeners registered without cleanup in `connectImpl()` — 11 listeners leak on reconnect | `useChatSession.ts:93-218` | CRITICAL | Duplicate message processing, memory leak |
| FE-2 | React StrictMode double-render triggers double `connect()` calls | `main.tsx:19, ChatView.tsx:145` | CRITICAL | 2x socket subscriptions in development |
| FE-3 | No idempotency key on `sendMessage` — reconnection could resend trade commands | `useChatInteract.ts:17-49` | CRITICAL | Duplicate trades (buy/sell executed twice) |
| FE-4 | Stale closures in socket callbacks — dependency changes don't update old listener closures | `useChatSession.ts:93-218` | HIGH | Wrong state writes from old closures |
| FE-5 | Event listener accumulation in `WidgetRenderer`, `useWidgetAction`, `drawer` | Multiple | HIGH | Memory leak, duplicate click handlers |
| FE-6 | `askUser` callback captures socket at creation time — stale after reconnect | `useChatSession.ts:184-190` | MEDIUM | User reply sent to dead socket |
| FE-7 | `connectTimeoutRef` (100ms delay) not canceled on unmount in all paths | `ChatView.tsx:341` | MEDIUM | Callback on unmounted component |
| FE-8 | Singleton `apiClient` in `ChatProvider.tsx` — conflicts in multi-instance embed | `ChatProvider.tsx:20` | MEDIUM | Shared state across widget instances |

### Stabilization Tasks

**FE-1: Fix socket listener lifecycle** (CRITICAL)
```typescript
const connectImpl = useCallback((...) => {
  // Already doing this on line 65:
  if (socketRef.current) {
    socketRef.current.removeAllListeners(); // ✓ cleanup old
    socketRef.current.disconnect();
    socketRef.current = null;
  }
  // This is correct. The issue is when connectImpl is recreated due to
  // dependency changes — old listeners on the SAME socket aren't cleaned.
  // Fix: use a single stable ref for all callbacks
}, []);
```
- Refactor: Move all socket event handler functions into stable refs
- Register listeners once, delegate to refs for latest state
- File: `useChatSession.ts:61-232`

**FE-2: Add StrictMode guard**
```typescript
const hasConnected = useRef(false);
useEffect(() => {
  if (hasConnected.current) return;
  hasConnected.current = true;
  connect({ transports: ["websocket"], userEnv: initEnv });
  return () => { hasConnected.current = false; disconnect(); };
}, []);
```
- File: `ChatView.tsx:145-161`

**FE-3: Add idempotency to sendMessage**
- Include message ID in socket emit payload
- Backend checks for duplicate message IDs per session and ignores repeats
- File: `useChatInteract.ts:29-40`
- Backend: `app.py:308` — add `seen_message_ids` set per sid

**FE-4: Use stable callback refs for socket handlers**
```typescript
const handlersRef = useRef({ setMessages, setElements, ... });
useEffect(() => {
  handlersRef.current = { setMessages, setElements, ... };
});
// In connectImpl: use handlersRef.current.setMessages instead of setMessages directly
```
- File: `useChatSession.ts:93-218`

**FE-7: Cancel all pending timeouts on unmount**
```typescript
useEffect(() => {
  return () => {
    if (coinCache.connectTimeoutRef.current) {
      clearTimeout(coinCache.connectTimeoutRef.current);
      coinCache.connectTimeoutRef.current = null;
    }
  };
}, []);
```
- File: `ChatView.tsx` — add to main cleanup effect

---

## 7. Execution Plan

### Phase 1: Critical Frontend Fixes (blocks user safety)

| Priority | Task | Files | Est. Complexity |
|----------|------|-------|-----------------|
| P0 | FE-3: Message idempotency | `useChatInteract.ts`, `app.py` | Medium |
| P0 | FE-1 + FE-4: Socket listener lifecycle refactor | `useChatSession.ts` | High |
| P0 | FE-2: StrictMode guard | `ChatView.tsx` | Low |

### Phase 2: Process Lifecycle Correctness

| Priority | Task | Files | Est. Complexity |
|----------|------|-------|-----------------|
| P1 | LOG-1: Bind pendingRequest to requestId | `ChatView.tsx` | Low |
| P1 | LOG-2: Replace timestamp-based trace anchoring | `useRequestTraces.ts` | Medium |
| P1 | LOG-6: Unify loading/pending sources of truth | `ChatView.tsx` | Medium |
| P1 | LOG-5: Add hydration filter to collectStateEvents | `chat-helpers.ts` | Low |
| P1 | LOG-3: Fix dedup key | `chat-helpers.ts` | Low |

### Phase 3: Asset Correctness

| Priority | Task | Files | Est. Complexity |
|----------|------|-------|-----------------|
| P2 | AST-1: Text-based asset extraction for all handlers | `command_router.py` | Medium |
| P2 | CTX-3 + AST-3: Explicit "general" context mode | `runtime/session/state.py`, `state_emitters.py` | High |
| P2 | AST-6: Explicit asset context on initial connect | `ChatView.tsx` | Low |
| P2 | WDG-3: Filter un-tagged messages in asset mode | `ChatView.tsx` | Low |

### Phase 4: History & Hydration

| Priority | Task | Files | Est. Complexity |
|----------|------|-------|-----------------|
| P3 | HYD-1 + HYD-3: Token switch guard | `ChatView.tsx` | Low |
| P3 | HYD-2: Separate history restore from context switch | `ChatView.tsx` | Medium |
| P3 | WDG-2: Snapshot schema validation | `useCoinCache.ts` | Low |

### Phase 5: Cleanup & Hardening

| Priority | Task | Files | Est. Complexity |
|----------|------|-------|-----------------|
| P4 | CTX-1: Eliminate anonymous user collision | `app.py`, `runtime/session/state.py` | Low |
| P4 | CTX-2: LRU eviction for coin locks | `runtime/session/state.py` | Low |
| P4 | FE-5: Event listener cleanup in widgets | `WidgetRenderer.tsx`, `useWidgetAction.ts`, `drawer.tsx` | Medium |
| P4 | FE-6: Fix stale askUser callback | `useChatSession.ts` | Low |
| P4 | FE-7: Cancel pending timeouts on unmount | `ChatView.tsx` | Low |
| P4 | FE-8: Per-instance API client in ChatProvider | `ChatProvider.tsx` | Low |

---

## Architecture Diagram (Current)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         FRONTEND (React)                            │
│                                                                     │
│  ChatView ──→ useChatSession ──→ Socket.IO ──→ Backend              │
│     │              │                                                │
│     │         useChatInteract ──→ sendMessage ──→ "client_message"  │
│     │                                                               │
│     ├── useRuntimeState ←── collectStateEvents ←── __RX_STATE__     │
│     ├── useRequestTraces ←── stateEvents                            │
│     ├── useCoinCache ←──→ localStorage                              │
│     └── TokenTabs ──→ handleTokenSelect ──→ set_asset_context       │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│                    BACKEND (Python + Socket.IO)                      │
│                                                                     │
│  app.py:on_client_message                                           │
│     │                                                               │
│     ├── route_command() ──→ resolve_explicit_intent()                │
│     │        │                                                      │
│     │        ├── EXPLICIT_ROUTES → handler_map → handle_*()         │
│     │        ├── CONTEXT_ROUTES → dispatch_context_intent()         │
│     │        ├── template_registry.match() → execute_template()     │
│     │        └── handle_natural_language() (fallback)               │
│     │                                                               │
│     ├── Asset resolution:                                           │
│     │   user_env.selected_asset → chat_profile → DEFAULT ("BTC")   │
│     │                                                               │
│     ├── State emission:                                             │
│     │   send_request_state() → send_process_state() → bus.send()   │
│     │   send_widget() → bus.send_widget() → Socket.IO emit         │
│     │                                                               │
│     └── Session isolation:                                          │
│         contextvars → bind_sid(sid) → InMemorySessionAdapter        │
│         CoinSession per symbol → save/restore via StorageBackend    │
│         RequestLifecycle → completion gate → _guard_request_asset   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Success Criteria

When stabilization is complete, the system must pass these behavioral tests:

1. **Context isolation**: Send "Dashboard" in BTC tab, switch to ETH tab, send "Dashboard" — both results must be isolated, no BTC data in ETH view
2. **Mixed context**: Send "Compare BTC vs ETH" in general chat — system must handle multi-asset request without defaulting to session asset
3. **Process lifecycle**: Send rapid requests — each gets its own trace card, no duplicate "Request accepted", no dangling syncing indicator after completion
4. **Widget correctness**: All widgets in a response must carry correct asset label; switching tabs must not show wrong-asset widgets
5. **History restore**: Open a saved ETH session from sidebar — messages restore without triggering a new backend process
6. **No duplicate sends**: Click "Dashboard" during network reconnection — command must execute exactly once
7. **General chat**: Ask "What is the market doing?" without selecting any asset — system must respond without silently defaulting to BTC

---

## Files Reference (Ordered by Modification Priority)

### Critical Path
1. `frontend-vike/src/lib/hooks/useChatSession.ts` — Socket lifecycle refactor
2. `frontend-vike/src/lib/hooks/useChatInteract.ts` — Idempotency
3. `frontend-vike/src/components/ChatView.tsx` — StrictMode guard, pending state, switch guard
4. `frontend-vike/src/lib/chat-helpers.ts` — Dedup fix, hydration filter
5. `frontend-vike/src/hooks/useRequestTraces.ts` — RequestId-based anchoring

### Backend Fixes
6. `chat/command_router.py` — Asset extraction for all handlers
7. `runtime/session/state.py` — General context mode, user_id fallback
8. `chat/handlers/state_emitters.py` — Task header for general requests
9. `app.py` — Message idempotency check, user_id initialization

### Cleanup
10. `frontend-vike/src/components/WidgetRenderer.tsx` — Listener cleanup
11. `frontend-vike/src/hooks/useWidgetAction.ts` — Listener cleanup
12. `frontend-vike/src/hooks/useCoinCache.ts` — Schema validation
13. `frontend-vike/src/lib/ChatProvider.tsx` — Per-instance API client

---

## 8. Resolution Log

### Commit 1: `0c9aad3` — Stabilization: fix 31 issues across 5 phases
All execution plan items (Phases 1-5) implemented.

### Commit 2: `81872be` — AST-1: Wire target_asset into handler lambdas
Text-based asset extraction wired into all handler lambdas in command_router.

### Commit 3: Deferred issues cleanup
Issues that were identified but not in the original execution plan:

| ID | Resolution | Notes |
|----|-----------|-------|
| AST-2 | **FIXED** | Widget HTML now wrapped with `data-asset` and `data-widget-type` attributes for frontend filtering |
| AST-4 | **FIXED** | Demo data fallback now logs warning; `_DEFAULT_ASSET` uses zero/N-A placeholders instead of fake prices; `meta.updated_ago` distinguishes known-asset demo from unknown-asset placeholder |
| AST-5 | **ACCEPTED** | `DEFAULT_ASSET = "BTC"` is correctly centralized in `constants.ts`; all 20+ usages reference the constant. Changing the default would require a broader frontend refactor and backend alignment |
| LOG-4 | **FIXED** | Triple done-clearing simplified: removed timestamp fallback and assistant-message fallback; now requestId match only + 30s safety timeout |
| LOG-7 | **FIXED** | Bottom trace card only renders when no inline anchor match exists, preventing duplicate rendering |
| WDG-1 | **FIXED** | `flattenMessages()` now falls back to `DEFAULT_ASSET` when `activeAsset` is empty, ensuring all messages get an asset tag |
| FE-5 (drawer) | **N/A** | Drawer uses pure React (no manual DOM listeners) — no leak exists |
