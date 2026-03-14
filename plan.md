# Cross-Chat Isolation & Widget Routing Fix — Implementation Plan

> **Status**: Ready for implementation
> **Date**: 2026-03-12
> **Scope**: Backend transport, hydration, frontend render isolation

---

## 1. Root Cause Analysis (Audit Summary)

### 1.1 Architecture Overview

The system uses **one Socket.IO connection (sid) per browser tab**. All coins (BTC, ETH, SOL, BNB) share the same socket. "Switching tabs" means:

1. Frontend calls `set_asset_context` action via HTTP POST
2. Backend saves old CoinSession, restores new CoinSession, runs `send_full_hydration()`
3. All messages flow through the same `sid` — there are **no Socket.IO rooms or namespaces per coin**

### 1.2 Bug #1 — `send_widget()` is warn-only on asset mismatch

**File**: `chat/handlers/widget_emitter.py:16-68`

```python
# Line 30-42: Detects mismatch but only logs a warning
if active_symbol and resolved_asset != active_symbol:
    logger.warning("Asset mismatch in send_widget: widget=%s active=%s type=%s", ...)
    # ← NO return, NO block. Widget continues to line 68:
await bus.send_widget(html, widget_type, resolved_asset)
```

**Impact**: When a BNB request completes while user switched to BTC tab, the BNB widget is sent to BTC chat. This is the direct cause of cross-chat widget bleed.

### 1.3 Bug #2 — Single shared transport, no per-coin routing

**File**: `chat/message_bus.py:59-129` (SocketIOMessageBus)

The bus resolves `sid` via `get_current_sid()` (contextvars) and emits directly to that sid. There is:
- No `chat_id` or `context_id` in the wire protocol
- No `assetSymbol` field in the Socket.IO `new_message` event payload
- No way for the frontend to reject a message that belongs to a different coin

The `data-asset` wrapper (line 45 of widget_emitter.py) is embedded inside HTML — not available as structured metadata for frontend filtering.

### 1.4 Bug #3 — Hydration replays everything into the shared stream

**File**: `chat/handlers/hydration.py:51-101`

`send_full_hydration()` replays all widgets from `cs.widget_stack` and all terminal state events from `cs.state_events` into the **same sid**. There is no "clear previous coin" signal — the frontend gets old-coin events interleaved with new-coin hydration events.

The frontend's `useCoinCache` (line 107-148 of `useCoinCache.ts`) tries to cache/restore per-coin messages **client-side**, but:
- Hydration events arrive as new Socket.IO messages and get **appended** to `messagesState`
- There is no `hydration_start` event to signal "clear old messages"
- `hydration_complete` exists but frontend doesn't use it to fence messages

### 1.5 Bug #4 — Frontend reprocesses completed flows

**File**: `frontend-vike/src/hooks/useProcessFlow.ts`

`reduceProcessFlow()` runs over the **entire** `stateEvents` array on every render. For completed flows (status=done), it still iterates all events and rebuilds state. The `#1: terminalIds` optimization helps but doesn't prevent re-computation — it only prevents stale active events from being used.

The real issue: `stateEvents` grows unboundedly per session (all coins concatenated), and `useMemo` fires on every `messages` change because `collectStateEvents` returns a new array reference each time.

### 1.6 Bug #5 — No idempotency on request records

**File**: `frontend-vike/src/hooks/useRequestRecords.ts`

`useRequestRecords` overwrites records by `requestId` (Map), which is idempotent for the final value. But:
- `anchoredRecords` in `ChatView.tsx:140-170` recalculates anchoring on every render
- `remoteLog("persistence-chain", ...)` fires on every render when records exist (line 173-182)
- This creates the "dozens of identical persistence-chain logs" symptom

---

## 2. Implementation Plan

### Phase P0.1 — Make `send_widget()` fail-closed on asset mismatch

**Priority**: CRITICAL — stops cross-chat bleed immediately
**Files**: `chat/handlers/widget_emitter.py`

**Changes**:
1. After the mismatch warning (line 42), add `return` to block sending
2. Instead, queue the widget into the correct CoinSession's `widget_stack` so it can be replayed when user switches back
3. Add a structured log event `widget_blocked_mismatch` for monitoring

```python
# widget_emitter.py:send_widget() — after mismatch warning
if active_symbol and resolved_asset != active_symbol:
    logger.warning(...)
    # P0.1: Queue to correct CoinSession instead of sending to wrong chat
    try:
        from runtime.session.state import get_coin_session
        cs = get_coin_session(resolved_asset)
        cs.append_widget({"html": html, "widget_type": widget_type, "asset": resolved_asset})
    except Exception:
        pass
    return  # ← BLOCK: do not send to wrong chat
```

**Tests to update**: `tests/unit/test_handlers_lifecycle.py` — update mismatch test to verify widget is NOT sent.

---

### Phase P0.2 — Add `assetSymbol` to wire protocol

**Priority**: CRITICAL — enables frontend filtering
**Files**: `chat/message_bus.py`

**Changes**:
1. Add `assetSymbol` field to every `new_message` event in `send_widget()` and `send_message()`
2. Add `assetSymbol` to `send_state()` payloads (already present in most state events)
3. Add `assetSymbol` to `element` events

```python
# message_bus.py:send_widget() — add assetSymbol to message
msg = self._make_msg(html, elements=elements)
msg["assetSymbol"] = resolved_asset  # ← NEW
await self._sio.emit("new_message", msg, to=sid)

# Also in element emit:
elements[0]["assetSymbol"] = resolved_asset  # ← NEW
await self._sio.emit("element", elements[0], to=sid)
```

---

### Phase P0.3 — Frontend: filter incoming messages by active coin

**Priority**: CRITICAL — prevents stale messages from rendering
**Files**: `frontend-vike/src/lib/hooks/useChatSession.ts`

**Changes**:
1. In the `new_message` handler (line 146-183), read `msg.assetSymbol`
2. Store `assetSymbol` on each `IStep` in messages state
3. In `flattenMessages` — use `step.assetSymbol` as the primary source (currently falls back to complex inference)

**No breaking changes** — `assetSymbol` on messages is additive. Existing messages without it continue to work via the current fallback logic.

---

### Phase P1.1 — Hydration fencing: `hydration_start` + frontend clear

**Priority**: HIGH — stops hydration from mixing coins
**Files**: `chat/handlers/hydration.py`, `frontend-vike/src/lib/hooks/useChatSession.ts`

**Backend changes**:
1. Emit `hydration_start` event **before** replaying widgets/states in `send_full_hydration()`
2. Include `assetSymbol` in both `hydration_start` and `hydration_complete`

```python
# hydration.py:send_full_hydration() — before widget replay
await bus.send_state({
    "event": "hydration_start",
    "isHydration": True,
    "assetSymbol": symbol,
})
```

**Frontend changes**:
1. On `hydration_start` event, clear `messagesState` and `elementState` for the **previous** coin
2. On `hydration_complete` event, unblock user interaction (`setIsSwitching(false)`)

This replaces the current 10s timeout-based approach (`ChatView.tsx:274-281`).

---

### Phase P1.2 — Add `chat_id` / `context_id` to transport

**Priority**: HIGH — proper isolation foundation
**Files**: `chat/message_bus.py`, `runtime/session/models.py`, `chat/handlers/widget_emitter.py`, `chat/handlers/hydration.py`

**Changes**:
1. Generate `chat_id = f"{sid}:{asset_symbol}"` for each coin session
2. Include `chatId` in every `new_message`, `element`, and state event
3. Frontend filters/groups messages by `chatId`

This is an evolution of the `ContextId` that already exists in `runtime/session/models.py:69-71` (`ContextId.coin(symbol)`) but is never sent over the wire.

---

### Phase P1.3 — Make process flow + request records idempotent on frontend

**Priority**: HIGH — stops re-render loops
**Files**: `frontend-vike/src/hooks/useProcessFlow.ts`, `frontend-vike/src/components/ChatView.tsx`

**Changes**:
1. **Stable stateEvents reference**: In `collectStateEvents()`, use a dedup key based on content hash instead of returning new arrays on every message append. Use `useMemo` with a stable comparator.

2. **Memoize anchoredRecords** properly — current dependency on `visibleMessages` causes recalc on every message. Extract anchor calculation into a separate `useMemo` that only depends on user message IDs (not full message objects).

3. **Remove debug remoteLog calls** from render path (`ChatView.tsx:173-189`) — move to `useEffect` with proper deps.

```typescript
// ChatView.tsx — move logging out of render
useEffect(() => {
  if (requestRecords.size > 0 || anchoredRecords.size > 0) {
    remoteLog("persistence-chain", { ... });
  }
}, [requestRecords.size, anchoredRecords.size]);
```

---

### Phase P2.1 — Scoped hydration: only replay active coin

**Priority**: MEDIUM — defense in depth
**Files**: `chat/handlers/hydration.py`, `chat/actions/navigation.py`

**Current behavior**: `send_full_hydration(symbol)` replays the correct coin's data, but the frontend has no way to discard events from the **previous** coin that are still in the `messages` array.

**Changes** (builds on P1.1):
1. After `hydration_start`, frontend drops all messages with `assetSymbol !== newCoin`
2. This is already partially implemented via `visibleMessages` filter (`ChatView.tsx:119-128`) but `messagesState` still accumulates everything

**Option A** (simpler): Keep accumulating in `messagesState`, rely on `visibleMessages` filter.
**Option B** (cleaner): On `hydration_start`, flush `messagesState` and start fresh for the new coin. Old coin messages are in `useCoinCache`.

**Recommendation**: Option A for now (less risk), with Option B as a follow-up.

---

### Phase P2.2 — WidgetBatch: enforce per-asset batching

**Priority**: MEDIUM
**Files**: `chat/handlers/widget_emitter.py`

**Current issue**: `WidgetBatch.send()` (line 140-147) iterates widgets and sends them without checking asset mismatch. Apply same fail-closed logic from P0.1.

```python
async def send(self, *, actions=None):
    for html, widget_type, asset in self._widgets:
        # P2.2: Apply same mismatch check as send_widget()
        resolved = (asset or "").upper()
        if resolved:
            active = ts.asset
            active_sym = active.symbol if active else ""
            if active_sym and resolved != active_sym:
                # Queue to correct CoinSession, don't send
                ...
                continue
        await bus.send_widget(html, widget_type, asset)
```

---

## 3. File Change Matrix

| Phase | File | Change Type | Lines |
|-------|------|-------------|-------|
| P0.1 | `chat/handlers/widget_emitter.py` | Edit | ~10 |
| P0.1 | `tests/unit/test_handlers_lifecycle.py` | Edit | ~10 |
| P0.2 | `chat/message_bus.py` | Edit | ~15 |
| P0.3 | `frontend-vike/src/lib/hooks/useChatSession.ts` | Edit | ~5 |
| P0.3 | `frontend-vike/src/lib/chat-helpers.ts` | Edit | ~5 |
| P1.1 | `chat/handlers/hydration.py` | Edit | ~10 |
| P1.1 | `frontend-vike/src/lib/hooks/useChatSession.ts` | Edit | ~20 |
| P1.1 | `frontend-vike/src/components/ChatView.tsx` | Edit | ~10 |
| P1.2 | `chat/message_bus.py` | Edit | ~15 |
| P1.2 | `runtime/session/models.py` | Edit | ~5 |
| P1.3 | `frontend-vike/src/lib/chat-helpers.ts` | Edit | ~15 |
| P1.3 | `frontend-vike/src/components/ChatView.tsx` | Edit | ~20 |
| P2.1 | `frontend-vike/src/components/ChatView.tsx` | Edit | ~10 |
| P2.2 | `chat/handlers/widget_emitter.py` | Edit | ~15 |

---

## 4. Testing Strategy

### Unit Tests
- `send_widget()` with mismatched asset: verify widget is **blocked** (not just warned)
- `send_widget()` with mismatched asset: verify widget is queued to correct CoinSession
- `send_widget()` with matching asset: verify normal flow unchanged
- `WidgetBatch.send()` with mixed assets: verify filtering
- `send_full_hydration()`: verify `hydration_start` event is emitted before replay

### Integration Tests
- Simulate BNB request completing while active=BTC → verify no widget delivered
- Simulate coin switch → verify `hydration_start` → widgets → `hydration_complete` sequence
- Simulate rapid coin switching (BTC→ETH→BTC) → verify no interleaving

### Frontend Tests
- `collectStateEvents`: verify stable reference when messages are appended (no content change)
- `flattenMessages`: verify `assetSymbol` from message metadata takes priority
- `useProcessFlow`: verify completed flow is not re-reduced on unrelated message append

---

## 5. Execution Order

```
P0.1 (send_widget fail-closed)     ✅ DONE — blocks mismatch + queues to correct CoinSession
  ↓
P0.2 (assetSymbol on wire)         ✅ DONE — chatId + assetSymbol in all wire messages
  ↓
P0.3 (frontend filter by asset)    ✅ DONE — IStep.assetSymbol from wire, flattenMessages priority
  ↓
P1.1 (hydration fencing)           ✅ DONE — hydration_start clears old messages on frontend
  ↓
P1.2 (chat_id on transport)        ✅ DONE — CoinSession.chat_id, /chat/:chatId URLs, REST endpoint
  ↓
P1.3 (idempotent frontend)         ✅ DONE — stable stateEvents ref, remoteLog in useEffect
  ↓
P2.1 (scoped hydration frontend)   ✅ DONE — visibleMessages filter + hydration_start clear
  ↓
P2.2 (WidgetBatch mismatch)        ✅ DONE — fail-closed in WidgetBatch.send()
```

---

## 6. Risk Assessment

| Risk | Mitigation |
|------|-----------|
| P0.1 blocks widgets user wanted to see later | Queue to CoinSession.widget_stack → replayed on next hydration |
| P0.2 breaks existing frontend parsing | `assetSymbol` is additive; existing code ignores unknown fields |
| P1.1 frontend clear-on-hydration loses messages | Messages saved to `useCoinCache` before switch (already implemented) |
| P1.2 chatId changes wire format | Frontend treats unknown fields as optional — no breakage |
| P1.3 changing useMemo deps may cause stale renders | Test with rapid message bursts + coin switching |

---

## 7. Summary

**One-line**: The system has one socket, one stream, and zero enforcement of coin boundaries — fix by making `send_widget` fail-closed, adding asset metadata to the wire protocol, fencing hydration, and making frontend processing idempotent.

**Estimated scope**: ~160 lines changed across 8 files, 6 phases from P0 to P2.
