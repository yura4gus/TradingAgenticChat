# Process UX V2 — Audit & Implementation Plan

## Audit Summary

Six root-cause issues found across backend emission logic, frontend rendering,
and UX blocking behavior. Each is traced to specific files and lines.

---

## BUG 1: Completion Wording Is Broken

### What happens now

`DoneFlowCard` (ProcessFlowCard.tsx:92) renders:

```
Analyzing Market Mood for BNB ready3 steps
```

### Root causes

**1a. `taskHeader` uses active verb form for completion text.**

- `ProcessFlow.create()` → `task_header_for_kind()` (process_vocabulary.py:125)
- Template: `"Analyzing Market Pulse for {asset}"` — this is an **active verb**
- `DoneFlowCard` fallback: `flow.completionSummary || `${flow.taskHeader} ready``
- Result: `"Analyzing Market Pulse for BNB ready"` — broken grammar

**1b. Step count glued to summary text with no separator.**

- ProcessFlowCard.tsx:103-108: `<span>{summary}</span>` immediately followed by
  `<span>{stepsCount} steps</span>` — no visual separator, no padding, no `·` dot

**1c. `completionSummary` from backend is inconsistent.**

- When handler calls `flow.finish("Market mood ready")` → summary = "Market mood ready"
- When auto-finish fires (process_flow.py:188): summary = `"3 steps completed"`
- When `emit_process_step_event` runs legacy dual-write (state_emitters.py:430):
  `finalCompletion = [f"{task_header} ready"]` — yet another "ready" string

**1d. Missing CSS for ProcessFlowCard.**

- `_process-ux-v2.scss` only has animation rules for `.rx-process-flow__dot--active`,
  `.rx-process-flow__step.is-active`, and `.rx-process-flow__live-dot`
- **No structural CSS exists** for `.rx-process-flow`, `.rx-process-flow__head`,
  `.rx-process-flow__title`, `.rx-process-flow__count`, `.rx-process-flow__steps`,
  `.rx-process-flow__step`, `.rx-process-flow--done`
- The card renders as unstyled DOM → text collapses into one line

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `frontend-vike/src/components/ProcessFlowCard.tsx` | 91-111 | DoneFlowCard uses taskHeader (active verb) + "ready" |
| `chat/process_vocabulary.py` | 68-92 | `_TASK_HEADERS` all use active verbs ("Analyzing…", "Building…") |
| `activities/process_flow.py` | 186-189 | Auto-finish uses generic "N steps completed" |
| `chat/handlers/state_emitters.py` | 428-433 | Legacy path builds `"{taskHeader} ready"` again |
| `frontend-vike/src/styles/_process-ux-v2.scss` | 242-275 | Only animation CSS; structural CSS missing |

---

## BUG 2: Duplicate Step Rendering (Dual Emission)

### What happens now

Every `process_step` V2 event triggers a **second** `process_state` legacy event
from the same function call. The frontend receives both, and depending on timing:
- The same step appears twice
- The completion state fires twice
- An already-completed active step re-renders after the result

### Root cause

`emit_process_step_event()` (state_emitters.py:479-548) does **dual-write**:

```python
# Line 504-508: Emit V2 event
payload = flow.to_event_payload()
await bus.send_state(payload)

# Line 510-537: ALSO emit legacy process_state
legacy_payload = { "event": "process_state", ... }
await bus.send_state(legacy_payload)
```

**Additionally**, `route_command()` (command_router.py:178-184) calls
`send_request_state("Request accepted", ...)` which triggers
`send_process_state()` — a **third** event before the handler even starts.

So for a single request like "market mood", the frontend receives:

1. `process_state` from `route_command` → "Request accepted"
2. `process_step` from flow.step("snapshot") → V2 active step
3. `process_state` from dual-write of #2 → legacy echo
4. `process_step` from flow.complete("snapshot") → V2 step done
5. `process_state` from dual-write of #4 → legacy echo
6. `process_step` from flow.step("market_mood") → V2 active step
7. `process_state` from dual-write of #6 → legacy echo
8. `process_step` from flow.complete("market_mood") → V2 step done
9. `process_state` from dual-write of #8 → legacy echo
10. `process_step` from flow.finish() → V2 done
11. `process_state` from dual-write of #10 → legacy done

**11 events for a 2-step flow.** The frontend `useProcessFlow` hook processes
all of them. While V2 events take precedence (line 75: `if (!hasV2Events && ...)`),
the legacy events still accumulate in `stateEvents` and can cause:
- Flash of the same step label from both V2 and legacy paths
- `completionSummary` mismatch between V2 ("Market mood ready") and legacy
  (`finalCompletion: ["Analyzing Market Pulse for BNB ready"]`)

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `chat/handlers/state_emitters.py` | 510-537 | Dual-write: every V2 event also sends legacy |
| `chat/handlers/state_emitters.py` | 428-433 | Legacy `finalCompletion` uses active-verb taskHeader |
| `chat/command_router.py` | 178-184 | Pre-handler `send_request_state` adds yet another event |
| `frontend-vike/src/hooks/useProcessFlow.ts` | 39-130 | Processes both V2 and legacy events |

---

## BUG 3: Quick Actions Globally Frozen During Flow

### What happens now

All hot command buttons (Dashboard, Market Mood, Ideas, etc.) become disabled
during any running request, even ones that wouldn't conflict.

### Root cause

`commandsBusy` (ChatView.tsx:507-511):

```typescript
const commandsBusy = !!(
  runtimeState.activeRequest?.status === "in_progress"
  || loading
  || pendingRequest
);
```

Three independent conditions, **any one** blocks everything:

1. `runtimeState.activeRequest` — from `process_state`/`request_state` events
2. `loading` — from Socket.IO `task_start`/`task_end` events (app.py:366-377)
3. `pendingRequest` — set locally on send (ChatView.tsx:303), cleared only on
   matching `requestId` done event (ChatView.tsx:208-216)

`HotCommands` receives `disabled={commandsBusy}` (line 756) — a single boolean
that disables ALL buttons. No per-command granularity.

**Timing issue**: `pendingRequest` is cleared only when a `process_state` or
`request_state` event with status `"done"` and matching `requestId` arrives.
If the handler uses V2 `process_step` events only (no legacy `request_state`),
the `pendingRequest` may never clear because the event check on line 210
only looks for `request_state` and `process_state`, not `process_step`.

**Stacking issue**: Even if event arrives, `pendingRequest.requestId` is set to
the local `outboundId` (ChatView.tsx:303) which is a frontend UUID — while
the backend `requestId` comes from `route_command`. They're **different IDs**.
So the requestId match on line 212 will **never succeed** for chat messages.

This means `pendingRequest` is only cleared by the 30-second safety timeout
(ChatView.tsx:241-244). During those 30 seconds, all quick actions are dead.

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `frontend-vike/src/components/ChatView.tsx` | 507-511 | `commandsBusy` is global OR of 3 conditions |
| `frontend-vike/src/components/ChatView.tsx` | 300-304 | `pendingRequest.requestId` = local UUID |
| `frontend-vike/src/components/ChatView.tsx` | 208-216 | Clearing requires matching requestId (never matches) |
| `frontend-vike/src/components/ChatView.tsx` | 241-244 | 30s safety timeout = 30s of frozen UI |
| `frontend-vike/src/components/HotCommands.tsx` | 19 | `disabled` prop is single boolean for all buttons |

---

## BUG 4: Upper/Lower Process Layers Conflict

### What happens now

For commands like "Generate trade ideas for BNB on 4H":
- An active step appears inline (anchored to user message)
- After the result widget renders, the same step label appears again below

### Root cause

ChatView renders ProcessFlowCard in **three** positions simultaneously:

1. **Inline** (line 672): when `processFlow.anchorMessageId === msg.id` and `overallStatus === "active"`
2. **Inline completion** (line 677): when `anchorMessageId === msg.id` and `overallStatus !== "active"`
3. **Bottom** (line 698): when `!processFlow.anchorMessageId`
4. **Live indicator** (line 703): when `overallStatus === "active"` and anchor exists

The `ProcessLiveIndicator` (line 703-709) shows the active step label **below
widgets**, while `ActiveFlowCard` shows it **inline above widgets**. If both
conditions match, the user sees the same step label twice.

Additionally, the legacy `RequestTraceCard` path (lines 684-693, 712-722) can
also render simultaneously if `!processFlow` evaluates to false in one check
but true in another due to timing of state updates.

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `frontend-vike/src/components/ChatView.tsx` | 671-709 | Three render positions for process flow + live indicator |
| `frontend-vike/src/components/ProcessFlowCard.tsx` | 182-198 | ProcessLiveIndicator duplicates active step label |

---

## BUG 5: Process History Not Normalized for Short Requests

### What happens now

Even for clean 2-step flows (market mood, whale tracker), the completed state
shows technical-looking text instead of clean history.

### Root cause

`DoneFlowCard` only shows a single summary line + step count. It does NOT render
the individual completed steps (ProcessFlowCard.tsx:91-112):

```tsx
function DoneFlowCard({ flow }: { flow: ProcessFlowState }) {
  const summary = flow.completionSummary || `${flow.taskHeader} ready`;
  const stepsCount = flow.completedSteps.length;
  return (
    <div className="rx-process-flow rx-process-flow--done">
      <div className="rx-process-flow__head">
        <span className="rx-process-flow__dot rx-process-flow__dot--done" />
        <span className="rx-process-flow__title">{summary}</span>
        {stepsCount > 0 && <span className="rx-process-flow__count">{stepsCount} steps</span>}
      </div>
    </div>
  );
}
```

- No step list in done state
- Summary text uses active verb from taskHeader
- The `RequestRecordCard` (which IS the rich inspectable card) only renders if
  `requestRecords.has(processFlow.requestId)` (ChatView.tsx:678-680), which
  depends on the `request_record` event arriving in time

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `frontend-vike/src/components/ProcessFlowCard.tsx` | 91-112 | DoneFlowCard shows no step history |

---

## BUG 6: Duplicate Flow Risk in Certain Command Paths

### What happens now

Some commands can trigger double process lifecycles:

- `handle_daily_alpha` (trade_service.py:43-57): Opens a `process_flow` for
  market_mood, then calls `handle_trade_plan` which opens its own `process_flow`
  via `run_trade_plan`. Two separate flows with potentially different request IDs.

- `handle_trade_plan` (trade_service.py:59-69): Calls `send_flow_state` AND
  `run_trade_plan` which internally creates its own `process_flow`. The
  `send_flow_state` event is a third type of state event (`flow_state`).

- Action callbacks (app.py:114-143): `handle_action` emits its own `task_start`/
  `task_end` pair. If the action triggers a handler that creates a `process_flow`,
  you get nested task_start/task_end + process lifecycle.

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `chat/services/trade_service.py` | 43-57 | daily_alpha opens flow then calls trade_plan (nested flows) |
| `chat/services/trade_service.py` | 59-69 | trade_plan sends flow_state + delegates to workflow |
| `workflows/trade_plan_workflow.py` | 56-124 | Creates its own process_flow |
| `app.py` | 132-134 | Action handler wraps with task_start/task_end |

---

## BUG 7: Frontend Dedup Collision Drops Step Completion Events

### What happens now

After the first step completes, subsequent step completions for the same request
are silently dropped by the frontend deduplication logic. This causes stale
`completedSteps` lists and can leave the UI showing an old active step.

### Root cause

`collectStateEvents()` (chat-helpers.ts:126-131) builds the dedup key as:

```typescript
const stepId = payload.step?.id || "";  // NULL when step is null!
const overall = payload.overallStatus || "";
const key = `ps2:${rid}:${stepId}:${overall}`;
```

When `complete_step()` runs on the backend, the `ProcessFlow.active_step` becomes
`None` (the completed step moves to `completed_steps`, no new active step is created).
The emitted payload has `step: null`.

So every step completion emits `step: null` → `stepId = ""` → same dedup key:

| Event | step.id | overallStatus | Dedup key | Accepted? |
|-------|---------|---------------|-----------|-----------|
| step("market_mood") | market_mood | active | `ps2:req1:market_mood:active` | YES |
| complete("market_mood") | (null) | active | `ps2:req1::active` | YES (first) |
| step("whale_tracker") | whale_tracker | active | `ps2:req1:whale_tracker:active` | YES |
| complete("whale_tracker") | (null) | active | `ps2:req1::active` | **NO — DROPPED** |
| finish() | (null) | done | `ps2:req1::done` | YES |

The second step completion is silently dropped. The frontend never sees the
updated `completedSteps` that includes whale_tracker.

### Files involved

| File | Lines | Issue |
|------|-------|-------|
| `frontend-vike/src/lib/chat-helpers.ts` | 126-131 | Dedup key uses `step?.id` which is null on completion |

### Fix

Include the number of completed steps in the dedup key:

```typescript
const stepId = payload.step?.id || "";
const overall = payload.overallStatus || "";
const completedCount = Array.isArray(payload.completedSteps) ? payload.completedSteps.length : 0;
const key = `ps2:${rid}:${stepId}:${overall}:${completedCount}`;
```

This ensures each step completion produces a unique key.

---

## Implementation Plan

### Phase A: Fix Completion Wording (Backend + Frontend)

**A1. Add completion-specific task headers** (process_vocabulary.py)

Add a parallel `_TASK_COMPLETION_HEADERS` dict that uses **noun form** instead of active verbs:

```python
_TASK_COMPLETION_HEADERS = {
    "dashboard":     "Dashboard for {asset}",
    "sentiment":     "Market Mood for {asset}",
    "whale_tracker": "Whale Tracker for {asset}",
    "trade_ideas":   "Trade Ideas for {asset}",
    "trade_setup":   "Trade Setup for {asset}",
    "analyze":       "Analysis for {asset}",
    ...
}
```

Add `def completion_header_for_kind(request_kind, asset_symbol) -> str`.

**A2. Use completion header in ProcessFlow.finish()** (process_step.py)

When `finish()` is called, store a `completion_header` that uses the noun form.
Add `completion_header` field to `ProcessFlow` and populate it in `finish()`.

**A3. Refactor DoneFlowCard to show structured completion** (ProcessFlowCard.tsx)

Replace the single-line summary with:

```tsx
function DoneFlowCard({ flow }) {
  const title = flow.completionHeader || flow.taskHeader;  // noun form
  const steps = flow.completedSteps;
  return (
    <div className="rx-process-flow rx-process-flow--done">
      <div className="rx-process-flow__head">
        <span className="rx-process-flow__dot rx-process-flow__dot--done" />
        <span className="rx-process-flow__title">{title}</span>
        <span className="rx-process-flow__status">Complete</span>
      </div>
      {steps.length > 0 && (
        <ul className="rx-process-flow__steps">
          {steps.map(step => <StepLine key={step.id} step={step} />)}
        </ul>
      )}
    </div>
  );
}
```

**A4. Add structural CSS for ProcessFlowCard** (_process-ux-v2.scss)

Add missing base styles:

```scss
.rx-process-flow { ... }
.rx-process-flow__head { display: flex; align-items: center; gap: 6px; }
.rx-process-flow__title { font-weight: 600; }
.rx-process-flow__status { color: $success-strong; margin-left: auto; }
.rx-process-flow__count { color: $faint-strong-up; }
.rx-process-flow__steps { list-style: none; padding-left: 16px; }
.rx-process-flow__step { display: flex; gap: 6px; }
.rx-process-flow--done { ... }
```

**Estimated changes**: 4 files, ~80 lines

---

### Phase B: Post-Result Dedupe (Kill Dual-Write)

**B1. Remove legacy dual-write from emit_process_step_event** (state_emitters.py)

Delete lines 510-548 (the entire legacy `process_state` emission block inside
`emit_process_step_event`). V2 `process_step` events are the source of truth.

**B2. Remove initial `send_request_state` from route_command** (command_router.py)

Delete lines 178-184. The handler's `process_flow` already emits the first event.
This eliminates the extra "Request accepted" event before the real flow starts.

**B3. Add `process_step` to pendingRequest clearing logic** (ChatView.tsx)

Line 210: Add `ev.event !== "process_step"` to the filter so V2 completion
events also clear the pending state:

```typescript
if (ev.event !== "request_state" && ev.event !== "process_state" && ev.event !== "process_step") continue;
```

**B4. Fix dedup collision in collectStateEvents** (chat-helpers.ts)

Line 129: Include `completedSteps.length` in the dedup key so consecutive
step completions with `step: null` don't collide:

```typescript
const completedCount = Array.isArray(payload.completedSteps) ? payload.completedSteps.length : 0;
const key = `ps2:${rid}:${stepId}:${overall}:${completedCount}`;
```

**B5. Ensure useProcessFlow ignores legacy events when V2 exists** (useProcessFlow.ts)

The current logic already does this (line 75), but verify after removing
dual-write that legacy-only paths (help, settings, credits) still work.

**Estimated changes**: 3 files, ~60 lines removed, ~10 added

---

### Phase C: Process Reducer / Renderer Cleanup

**C1. Remove ProcessLiveIndicator from ChatView** (ChatView.tsx)

Delete lines 703-709. The `ActiveFlowCard` already shows the active step inline.
The live indicator is redundant and causes the duplicate display.

**C2. Simplify render logic to two positions only** (ChatView.tsx)

- **Inline** (anchored to user message): active OR done
- **Bottom** (no anchor): only when no matching message exists

Remove the three-position split. Remove the complex `Date.parse` condition.

**C3. Remove legacy RequestTraceCard fallback** (ChatView.tsx)

If V2 events are now the only path (after Phase B), the legacy trace card
at lines 684-693 and 712-722 can be removed or gated behind a feature flag.

**Estimated changes**: 1 file, ~40 lines removed

---

### Phase D: Quick Actions Granular Unlock

**D1. Replace global `commandsBusy` with per-action logic** (ChatView.tsx)

Split into:
- `isFlowActive`: derived from `processFlow?.overallStatus === "active"`
- `isTaskLoading`: from `loading` (task_start/task_end)

```typescript
const commandsBusy = isFlowActive || isTaskLoading;
```

Remove `pendingRequest` from the busy calculation entirely. It was a local
workaround that never matched backend request IDs.

**D2. Fix pendingRequest clearing** (ChatView.tsx)

Instead of matching `requestId` (which never matches), clear `pendingRequest`
when:
- `loading` transitions from `true` to `false` (task_end received)
- OR on `process_step` with `overallStatus === "done"`

**D3. Allow non-conflicting actions during flow** (HotCommands.tsx)

Add per-command conflict detection. During an active flow, only block commands
of the **same type** as the running flow:

```tsx
<button
  disabled={disabled && item.value === runningCommandType}
  ...
>
```

"Free" commands (dashboard, orders, status, feed) should never be blocked.
Paid commands can optionally queue or show "In progress" tooltip.

**D4. Reduce safety timeout from 30s to 8s** (ChatView.tsx:241-244)

30 seconds of frozen UI is too long. 8 seconds is sufficient as a safety net.

**Estimated changes**: 2 files, ~30 lines

---

### Phase E: Recheck Command Paths for Duplicate Flows

**E1. Fix handle_daily_alpha double flow** (trade_service.py)

Currently opens `process_flow` for market_mood, exits it, then calls
`handle_trade_plan` which creates a new flow. This causes two separate
process flow lifecycles in one request.

Fix: Make `handle_daily_alpha` use a single `process_flow` that covers both
the mood step and the trade plan steps. Or: pass the existing flow emitter
to the trade plan workflow.

**E2. Remove send_flow_state from handle_trade_plan** (trade_service.py:65)

`send_flow_state("setup_flow")` emits a `flow_state` event that adds noise
to the event stream. The `process_flow` inside `run_trade_plan` already
handles all process events.

**E3. Remove extra task_start/task_end from handle_action** (app.py:132-134)

Action callbacks should NOT wrap with task_start/task_end when the action
handler internally creates a `process_flow` (which handles its own lifecycle).
Move task_start/task_end inside only the actions that don't use process_flow.

**E4. Audit all handler paths for consistent lifecycle**

Each handler should have exactly ONE process flow lifecycle:
- `handler_span` (logging only, no events)
- `process_flow` (step events + completion + request record)

No handler should mix `send_request_state` + `process_flow` + `send_flow_state`.

### Commands to recheck

| Command | Handler | Issue |
|---------|---------|-------|
| `market mood` | `handle_sentiment` | Clean (single flow). Verify no dual emit. |
| `trade ideas` | `handle_trade_ideas` | Clean. Verify `batch.send()` + `flow.complete()` order. |
| `daily alpha` | `handle_daily_alpha` | **Double flow**: mood flow → trade_plan flow |
| `plan` | `handle_trade_plan` | `send_flow_state` + delegated `run_trade_plan` flow |
| `analyze` | `handle_btc_analysis` | Clean (single flow) |
| `dashboard` | `handle_dashboard` | Uses `chat_pipeline` — verify no parallel flow |
| Action buttons | `handle_action` | Wraps with `task_start`/`task_end` + handler flow |

**Estimated changes**: 3 files, ~40 lines

---

## Execution Order

| Phase | Priority | Risk | Effort |
|-------|----------|------|--------|
| A (Completion wording) | P0 | Low | ~2h |
| B (Kill dual-write) | P0 | Medium | ~1.5h |
| D (Quick actions unlock) | P0 | Low | ~1h |
| C (Renderer cleanup) | P1 | Low | ~1h |
| E (Command path audit) | P1 | Medium | ~2h |

**Recommended order**: B → A → D → C → E

- B first: removing dual-write simplifies everything downstream
- A second: fixes the most visible UX issue
- D third: unblocks user interaction
- C and E are cleanup that prevents regressions

---

## Test Matrix

After implementation, verify these scenarios:

| Scenario | Expected |
|----------|----------|
| `market mood for BNB` | Title: "Market Mood for BNB" · Status: "Complete" · 2 steps listed |
| `trade ideas for BNB on 4H` | Single flow, no duplicate "Summarizing signal" |
| `today's alpha for BTC` | Single unified flow (mood + plan), not two separate ones |
| Quick action during flow | Non-conflicting buttons remain clickable |
| `plan for ETH` | No `flow_state` noise, clean setup flow |
| Action button after widget | No extra task_start/task_end wrapper |
| Rapid command sequence | No frozen UI beyond 8s, no stale pendingRequest |
