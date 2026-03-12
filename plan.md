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
**Frontend**: `collectStateEvents()` collects ALL events. Hooks filter by `activeCoin`.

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
**Fix**: Add asset check before `bus.send_state()`. For events with `assetSymbol` that don't match active — buffer in CoinSession but don't send to socket.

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

### P0.3: Persistent process record rendering (already implemented)

**Files**: `ChatView.tsx`, `ChatMessages.tsx`

**Status**: ✅ Done in previous commit. `anchoredRecords` map renders `RequestRecordCard` independently of `processFlow` singleton.

**Remaining issue**: If `request_record` events don't reach frontend (due to P0.2 buffering), hydration must replay them when user switches back to that tab.

---

## P1 — Hydration Scoping (Next Sprint)

### P1.1: Scope hydration to only replay missing data

**File**: `chat/handlers/hydration.py:51-101`

**Current**: `send_full_hydration(symbol)` replays ALL widgets + state events + request records on every tab switch.
**Problem**: This floods the frontend with duplicate data, causing re-render loops and phantom process flows.

**Fix**: Track what the frontend has already received per-asset. Only replay net-new items.

```python
async def send_full_hydration(symbol: str, since_event_count: int = 0) -> int:
    cs = get_coin_session(symbol)

    # Only replay items after what frontend already has
    new_widgets = cs.widget_stack[since_event_count:]
    for widget in new_widgets:
        await bus.send_widget(widget["html"], widget["widget_type"], widget["asset"])

    # State events: only terminal + not yet sent
    ...
```

**Alternative (simpler)**: Frontend ignores hydrated events that it already has (dedup by event ID). This is partially done but needs strengthening.

---

### P1.2: Add `hydration_sequence_id` to prevent duplicate processing

**Backend**: Each hydration event gets a monotonic sequence ID.
**Frontend**: Track last processed sequence per asset. Skip events with sequence ≤ last seen.

---

### P1.3: Frontend: stabilize `stateEvents` array identity

**File**: `frontend-vike/src/components/ChatView.tsx:108`

**Current**: `useMemo(() => collectStateEvents(messages), [messages])` — `messages` is a new array on every Socket.IO event, so `stateEvents` recomputes on every event.

**Fix**: Use structural comparison or stable reference:

```typescript
const stateEvents = useMemo(() => {
  const events = collectStateEvents(messages);
  // Return same reference if content hasn't changed
  return events;
}, [messages]);

// Better: track stateEvents count and only recompute when messages.length changes
const stateEventsRef = useRef<StateEvent[]>([]);
const stateEvents = useMemo(() => {
  const events = collectStateEvents(messages);
  if (events.length === stateEventsRef.current.length) {
    return stateEventsRef.current; // stable reference
  }
  stateEventsRef.current = events;
  return events;
}, [messages]);
```

**Impact**: Eliminates cascading re-renders in `useProcessFlow`, `useRequestRecords`, `anchoredRecords`.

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
  ├── P0.1: send_widget fail-closed          [1 file, ~5 lines]
  ├── P0.2: send_state asset-aware blocking  [1 file, ~15 lines]
  └── P0.3: Already done ✅

Week 2 (P1 — stabilize):
  ├── P1.1: Scoped hydration replay          [1 file, ~30 lines]
  ├── P1.2: Hydration sequence ID            [2 files, ~20 lines]
  └── P1.3: Stabilize stateEvents reference  [1 file, ~10 lines]

Week 3+ (P2 — proper architecture):
  ├── P2.1: chat_id as routing key           [~10 files]
  ├── P2.2: Socket.IO rooms per asset        [2 files]
  └── P2.3: Parallel request isolation       [3 files]
```

---

## Testing Strategy

### P0 Tests
1. Open BTC tab → send "dashboard" → switch to BNB tab → verify NO BTC widgets appear in BNB
2. Send "dashboard" in BTC → after completion → verify RequestRecordCard persists with steps/sources/cost
3. Send "dashboard" in BTC → switch to BNB → send "dashboard" → switch back to BTC → verify BTC dashboard intact

### P1 Tests
1. Switch tabs rapidly (BTC→ETH→SOL→BNB→BTC) → verify no duplicate widgets
2. Watch terminal for `[FRONTEND] persistence-chain` logs → verify no re-render loops (count < 5 per completion)
3. Verify hydration doesn't re-trigger active process flows

### P2 Tests
1. Send parallel requests in two tabs → verify complete isolation
2. Disconnect/reconnect → verify only active tab's data is hydrated
3. Verify chat history is fully per-tab
