# Chat Isolation & Process Persistence — Implementation Plan

## Problem Summary

The system runs as **one shared event stream** per Socket.IO session, but the UI presents **multiple separate chat tabs** (per asset). This causes:

1. **Cross-chat widget bleed** — BTC widgets appear in BNB tab
2. **Process steps disappear** — thinking logs don't persist after completion
3. **Hydration pollutes** — tab switch replays old data into the shared stream
4. **Re-render loops** — completed flows recompute dozens of times

---

## Architecture (Current State)

```
Browser ──── 1 Socket.IO ──── 1 sid ──── Backend
                │
                ├── BTC tab ─┐
                ├── ETH tab ─┤  all share same socket + message stream
                ├── SOL tab ─┤  activeToken switches filter on frontend
                └── BNB tab ─┘
```

**Backend**: One `CoinSession` per asset, but all events sent to same `sid`.
**Frontend**: `collectStateEvents()` collects ALL events (no asset filter). Hooks filter downstream.

---

## Audit Findings

### Backend: Transport Layer

| Component | File | Behavior | Issue |
|-----------|------|----------|-------|
| `send_widget()` | `widget_emitter.py:16-68` | Warns on mismatch, **continues sending** | **Fail-open** — AST-2 |
| `WidgetBatch.send()` | `widget_emitter.py:140-142` | No mismatch check at all | **No guard** |
| `_buffer_state_event()` | `emitter_common.py` | Sends to socket regardless of asset | **No isolation** |
| `_guard_request_asset()` | `emitter_common.py:33-64` | Maps request_id→asset, re-maps if mismatch | ✅ Robust |
| `CoinSession` | `models.py:25-179` | Per-symbol state container | ✅ Sound |
| Per-coin locks | `state.py:84-99` | Prevents concurrent save/restore of same coin | ✅ Safe |
| Asset text extraction | `command_router.py:88-92` | Only 10 routes; **"dashboard" missing** | AST-1 |

### Backend: Hydration

| Aspect | Details |
|--------|---------|
| Primary function | `send_full_hydration(symbol)` — `hydration.py:51-101` |
| Trigger | Asset switch (`on_set_asset_context`) only |
| Scope | Single coin per call |
| What's replayed | Widgets (≤50) + terminal state events (≤160) + request records (≤50) |
| Flag | `isHydration: true` on all replayed items |
| `compact_state_events()` | Removes intermediate events on request completion, keeps only `status=done` |
| Problem | Replays ALL data for that coin on every tab switch — causes duplicates |

### Frontend: Render Isolation

| Component | Asset Filter | Hydration Handling | Re-render Issue |
|-----------|-------------|-------------------|-----------------|
| `visibleMessages` | ✅ `ChatView.tsx:123-127` | N/A | OK |
| `collectStateEvents` | **✗ Global** — `chat-helpers.ts:101-156` | Partial (skips non-terminal hydrated) | **Creates new array every render** |
| `useProcessFlow` | ✅ `useProcessFlow.ts:56` | ✅ Skips all hydrated | Over-dependent on stateEvents |
| `useRequestRecords` | ✅ `useRequestRecords.ts:23` | Not checked | Over-dependent on stateEvents |
| `anchoredRecords` | **✗** — uses unfiltered `stateEvents.find()` | N/A | Cross-asset anchoring possible |
| `remoteLog` calls | N/A | N/A | **Fires in render body** (not useEffect) |

### Key Root Causes

1. **`send_widget()` fail-open** — warns but sends widget to wrong chat
2. **`collectStateEvents` is global** — no asset filter, new array reference every message
3. **`anchoredRecords` leaks cross-asset** — `stateEvents.find()` searches ALL assets
4. **`remoteLog` in render** — synchronous calls in render body cause log spam
5. **Hydration replays everything** — no dedup against what frontend already has
6. **Inconsistent hydration filtering** — `collectStateEvents` keeps terminal hydrated; `useProcessFlow` skips ALL hydrated

---

## P0 — Critical Fixes (Immediate)

### P0.1: Make `send_widget()` fail-closed on asset mismatch

**File**: `chat/handlers/widget_emitter.py:26-42`

**Current**: Logs warning, continues sending widget to wrong chat.
**Fix**: Return early when asset mismatch is detected.

```python
# Line 30-42: After the warning, add:
if active_symbol and resolved_asset != active_symbol:
    logger.warning(...)
    return  # ← BLOCK the widget, don't send to wrong chat
```

**Also apply to**: `WidgetBatch.send()` (line 140-142) — filter out mismatched widgets before sending.

**Impact**: Eliminates cross-chat widget bleed immediately.

---

### P0.2: Make `send_state()` asset-aware with blocking

**File**: `chat/handlers/emitter_common.py` — `_buffer_state_event()`

**Current**: State events (process_step, request_record) are sent regardless of active asset.
**Fix**: Buffer in CoinSession always, but only send to socket if asset matches active.

```python
async def _buffer_state_event(asset_symbol: str, payload: dict) -> None:
    # Buffer in CoinSession (always)
    cs = get_coin_session(asset_symbol)
    cs.append_state_event(payload)

    # Only send to socket if this is the active asset
    active = ts.asset
    active_symbol = active.symbol if active else ""
    if active_symbol and asset_symbol and asset_symbol != active_symbol:
        logger.debug("State event buffered but not sent: event=%s asset=%s active=%s",
                      payload.get("event"), asset_symbol, active_symbol)
        return

    await bus.send_state(payload)
```

**Impact**: Process steps, request records, and other state events only go to the correct chat.

---

### P0.3: Persistent process record rendering

**Files**: `ChatView.tsx`, `ChatMessages.tsx`

**Status**: ✅ Done in previous commit. `anchoredRecords` map renders `RequestRecordCard` independently of `processFlow` singleton.

**Remaining issue**: If `request_record` events don't reach frontend (due to P0.2 buffering), hydration must replay them when user switches back to that tab. This is already handled by `send_full_hydration()`.

---

### P0.4: Move `remoteLog` calls from render body to `useEffect`

**File**: `frontend-vike/src/components/ChatView.tsx:173-189`

**Current**: `remoteLog()` calls execute synchronously in render — fires dozens of times.
**Fix**: Wrap in `useEffect` with proper dependencies.

```typescript
useEffect(() => {
  if (requestRecords.size > 0 || anchoredRecords.size > 0) {
    remoteLog("persistence-chain", { ... });
  }
  if (processFlow) {
    remoteLog("processFlow", { ... });
  }
}, [requestRecords.size, anchoredRecords.size, processFlow?.requestId, processFlow?.overallStatus]);
```

---

### P0.5: Add "dashboard" to asset text extraction routes

**File**: `chat/command_router.py:88-92`

**Current**: `_ASSET_EXTRACT_ROUTES` doesn't include "dashboard".
**Fix**: Add "dashboard" so "dashboard ETH" on BTC tab correctly targets ETH.

```python
_ASSET_EXTRACT_ROUTES = {
    "analyze", "snapshot", "trade_plan", "ideas", "compare",
    "market_mood", "whale_tracker", "daily_alpha", "risk", "token_safety",
    "dashboard",  # ← ADD
}
```

---

## P1 — Stabilization (Next Sprint)

### P1.1: Stabilize `stateEvents` array identity

**File**: `frontend-vike/src/components/ChatView.tsx:108`

**Current**: `useMemo(() => collectStateEvents(messages), [messages])` — `messages` is a new array on every Socket.IO event, so `stateEvents` recomputes and creates a new reference every time.

**Fix**: Use stable reference when content hasn't changed:

```typescript
const stateEventsRef = useRef<StateEvent[]>([]);
const stateEvents = useMemo(() => {
  const events = collectStateEvents(messages);
  if (events.length === stateEventsRef.current.length) {
    return stateEventsRef.current; // stable reference prevents downstream re-renders
  }
  stateEventsRef.current = events;
  return events;
}, [messages]);
```

**Impact**: Eliminates cascading re-renders in `useProcessFlow`, `useRequestRecords`, `anchoredRecords`.

---

### P1.2: Fix `anchoredRecords` cross-asset leak

**File**: `frontend-vike/src/components/ChatView.tsx:151`

**Current**: `stateEvents.find()` searches ALL assets for timing — can anchor to wrong-asset events.
**Fix**: Filter `stateEvents` by active asset before searching:

```typescript
const firstEvent = stateEvents.find(
  (ev) => (ev.event === "process_step" || ev.event === "process_state")
    && ev.requestId === requestId
    && (!ev.assetSymbol || String(ev.assetSymbol).toUpperCase() === activeAsset),  // ← ADD
);
```

---

### P1.3: Scope hydration to only replay missing data

**File**: `chat/handlers/hydration.py:51-101`

**Current**: `send_full_hydration(symbol)` replays ALL widgets + state events + request records on every tab switch.
**Fix**: Track what the frontend has already received per-asset. Only replay net-new items.

**Alternative (simpler)**: Frontend already marks hydrated events with `isHydration: true`. Strengthen frontend dedup:
- Add unique event IDs to all state events
- Frontend skips events with IDs it already has

---

### P1.4: Consistent hydration event filtering

**Current inconsistency**:
- `collectStateEvents`: keeps terminal hydrated events (done/failed/stopped)
- `useProcessFlow`: skips ALL hydrated events
- `useRequestRecords`: doesn't check `isHydration` at all

**Fix**: Align all hooks — terminal hydrated events should be kept everywhere (they represent completed work).

---

## P2 — Chat ID Architecture (Future)

### P2.1: Introduce `chat_id` as first-class routing key

**Current model**: `asset_symbol` is the routing key. No `chat_id`.
**Target model**: Each tab gets a `chat_id`. Messages, widgets, state events all carry `chat_id`.

```
chat_id = f"{session_id}:{asset_symbol}"  # or UUID
```

**Changes required**:
- `CoinSession` gets a `chat_id` field
- All `send_*()` functions include `chat_id` in payload
- Frontend filters by `chat_id` instead of `asset_symbol`
- Socket.IO rooms per `chat_id` (instead of per `sid`)

### P2.2: Socket.IO rooms per asset

**Current**: All events go to `sid` (one socket).
**Target**: Join/leave rooms per asset tab.

```python
# Backend: on tab switch
await sio.enter_room(sid, f"chat:{session_id}:{symbol}")
await sio.leave_room(sid, f"chat:{session_id}:{prev_symbol}")

# Send events to room instead of sid
await sio.emit("new_message", msg, room=f"chat:{session_id}:{symbol}")
```

**Frontend**: No filtering needed — only receives events for current room.

### P2.3: Parallel request isolation

**Current**: `CoinSession.active_request_id` is a single field. One request at a time per asset.
**Target**: Allow parallel requests across different assets without interference.

Already partially solved by P0.2 (asset-aware blocking). Full isolation requires `chat_id` routing (P2.1).

---

## Implementation Order

```
Week 1 (P0 — stop the bleeding):
  ├── P0.1: send_widget fail-closed              [1 file, ~5 lines]
  ├── P0.2: send_state asset-aware blocking      [1 file, ~15 lines]
  ├── P0.3: Already done ✅
  ├── P0.4: remoteLog → useEffect                [1 file, ~10 lines]
  └── P0.5: dashboard → asset extraction routes  [1 file, ~1 line]

Week 2 (P1 — stabilize):
  ├── P1.1: Stabilize stateEvents reference      [1 file, ~10 lines]
  ├── P1.2: Fix anchoredRecords cross-asset leak  [1 file, ~3 lines]
  ├── P1.3: Scoped hydration replay              [1 file, ~30 lines]
  └── P1.4: Consistent hydration filtering       [3 files, ~10 lines]

Week 3+ (P2 — proper architecture):
  ├── P2.1: chat_id as routing key               [~10 files]
  ├── P2.2: Socket.IO rooms per asset            [2 files]
  └── P2.3: Parallel request isolation           [3 files]
```

---

## Testing Strategy

### P0 Tests
1. Open BTC tab → send "dashboard" → switch to BNB tab → verify NO BTC widgets appear in BNB
2. Send "dashboard" in BTC → after completion → verify RequestRecordCard persists with steps/sources/cost
3. Send "dashboard" in BTC → switch to BNB → send "dashboard" → switch back to BTC → verify BTC dashboard intact
4. Check terminal — verify `[FRONTEND]` logs appear only once per state change, not dozens of times

### P1 Tests
1. Switch tabs rapidly (BTC→ETH→SOL→BNB→BTC) → verify no duplicate widgets
2. Watch terminal for `[FRONTEND] persistence-chain` logs → verify no re-render loops (count < 5 per completion)
3. Verify hydration doesn't re-trigger active process flows
4. Verify `anchoredRecords` never shows records from a different asset

### P2 Tests
1. Send parallel requests in two tabs → verify complete isolation
2. Disconnect/reconnect → verify only active tab's data is hydrated
3. Verify chat history is fully per-tab
