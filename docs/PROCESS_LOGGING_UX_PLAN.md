# Process / Logging / Syncing UX — Audit & Implementation Plan

> **Date**: 2026-03-11
> **Status**: Draft — pending team review
> **Scope**: Universal process/logging layer for all chat flows, sessions, widgets, and scenarios

---

## Table of Contents

1. [Audit Summary](#1-audit-summary)
2. [Architecture Overview (Current)](#2-architecture-overview-current)
3. [Gap Analysis](#3-gap-analysis)
4. [Implementation Plan](#4-implementation-plan)
5. [File Map](#5-file-map)
6. [Migration Strategy](#6-migration-strategy)
7. [Acceptance Criteria](#7-acceptance-criteria)

---

## 1. Audit Summary

### 1.1 Backend Architecture

The system follows a clean pipeline architecture:

```
User Message → IntentRouter → PlanBuilder → AgentOrchestrator → PipelineRun
                                                                    ↓
                                              State Emitters ← Workflow ← Widget Assembly
                                                    ↓
                                              MessageBus (Socket.IO) → Frontend
```

**Key backend files audited:**

| File | Role | Status |
|---|---|---|
| `chat/pipeline.py` | ChatPipeline — route → plan → execute → trace | Solid orchestration facade |
| `agents/orchestrator.py` | AgentOrchestrator — scenario dispatch + parallel fetch | Real runtime tracing via PipelineTrace/StageTrace |
| `chat/request_lifecycle.py` | RequestLifecycle state machine (accepted → in_progress → done/stopped/failed) | Well-designed, immutable transitions |
| `chat/handlers/state_emitters.py` | send_request_state, send_process_state, send_widget, send_pipeline_summary | **Primary source of issues** — complex, dual-emit, duplication-prone |
| `chat/handlers/constants.py` | STAGE_LABELS, _PROCESS_STANDARD, _EXPANDED_KINDS | Static step definitions, not runtime-driven |
| `chat/message_bus.py` | SocketIOMessageBus + DualWriteMessageBus | Clean transport abstraction |
| `activities/widget_assembly.py` | assemble_pipeline_widgets — iterate, validate, render, send | Emits steps per widget but no interleaved flow |
| `workflows/dashboard_workflow.py` | Dashboard workflow — progressive widget streaming | Good pattern, but steps/widgets are sequential, not interleaved |
| `chat/handlers/hydration.py` | Replay widgets + state events on coin switch | Only replays terminal events (correct) |

### 1.2 Frontend Architecture

| File | Role | Status |
|---|---|---|
| `frontend-vike/src/components/ChatView.tsx` | Main chat UI — messages, traces, actions | Complex, ~700 lines |
| `frontend-vike/src/components/RequestTraceCard.tsx` | Renders process trace card (active step, history, completion) | Closest to desired UX but has issues |
| `frontend-vike/src/components/MessageBubble.tsx` | Renders message (text/markdown/widget) | No process awareness |
| `frontend-vike/src/hooks/useRuntimeState.ts` | Reduces state events into typed RuntimeState | Clean reducer, filters by coin |
| `frontend-vike/src/hooks/useRequestTraces.ts` | Builds RequestTraceCard array from state events | Complex trace building logic |
| `frontend-vike/src/lib/trace-helpers.tsx` | Stage labels, compact status, summary lines | **Hardcoded frontend logic duplicating backend** |
| `frontend-vike/src/lib/chat-helpers.ts` | flattenMessages, collectStateEvents | State event dedup, message flattening |
| `frontend-vike/src/types/runtime.ts` | ProcessStateEvent, RuntimeState, etc. | Good typed contracts |
| `frontend-vike/src/types/chat.ts` | RequestTraceCard, FlatMessage, StateEvent | Good but missing agent fields |

### 1.3 Event Flow (Current)

```
Backend Service Handler
  ├─ send_request_state("Collecting context", progress=8)
  │     └─ → send_process_state() → bus.send_state({event:"process_state", ...})
  │                                      └─ Socket.IO emit("new_message", {output:"__RX_STATE__:..."})
  ├─ [pipeline runs, widgets rendered]
  ├─ send_widget(html, type, asset) → bus.send_widget() → Socket.IO emit
  ├─ send_request_state("Dashboard ready", status="done", progress=100)
  │     └─ → send_process_state() with finalCompletion
  └─ bus.ask_action(summary, actions)

Frontend
  ├─ collectStateEvents() — extracts __RX_STATE__ payloads from messages
  ├─ useRuntimeState() — reduces events into typed state
  ├─ useRequestTraces() — builds RequestTraceCard from process_state events
  ├─ ChatView renders:
  │    ├─ MessageBubble per visible message (text + widgets)
  │    ├─ RequestTraceCardView anchored to user message
  │    └─ LiveIndicator at bottom if process continues after widgets
  └─ RequestTraceCard shows: taskHeader, compactStatus, timeline, widgetStates, finalCompletion
```

---

## 2. Architecture Overview (Current)

### 2.1 Process State Payload (Backend → Frontend)

```json
{
  "event": "process_state",
  "requestId": "abc123",
  "requestKind": "dashboard",
  "status": "in_progress",
  "progress": 42,
  "assetSymbol": "BTC",
  "stage": "Building market mood",
  "mode": "expanded",
  "taskHeader": "Building Dashboard for BTC",
  "compactStatus": "Reviewing market mood",
  "contextLine": "Context: BTC pipeline",
  "expandedSteps": ["Collecting context", "Checking price action", ...],
  "widgetAssemblyStates": ["gathering market snapshot", "building mood widget", ...],
  "finalCompletion": ["Building Dashboard for BTC ready", "5 widget states built", ...]
}
```

### 2.2 Step Definitions (Current — constants.py)

Steps are **statically defined** in `_PROCESS_STANDARD`:

```python
"dashboard": {
    "task": "Building Dashboard for {asset}",
    "steps": [
        "Collecting market context",
        "Checking price action",
        "Scanning whale activity",
        "Building dashboard widgets",
        "Preparing final summary",
    ],
    "widgets": [
        "gathering market snapshot",
        "building mood widget",
        ...
    ],
}
```

**Problem**: These are **not runtime-driven**. The backend defines all steps upfront, then emits process_state events that reference these pre-defined steps. The frontend also re-derives step labels independently in `trace-helpers.tsx`.

---

## 3. Gap Analysis

### 3.1 CRITICAL: Steps Are Not Runtime-Driven (Requirement §2)

**Current**: `_PROCESS_STANDARD` in `constants.py` defines all steps statically. The `expandedSteps` field in process_state is populated from these static definitions, not from actual runtime events.

**Required**: Steps must reflect what is **actually happening** — real pipeline stages, real agent execution, real data fetch states.

**Evidence**:
- `state_emitters.py:397` — `_process_steps()` returns static list from `_PROCESS_STANDARD`
- `state_emitters.py:323-345` — `_process_widget_states()` also builds from static + keyword matching
- Real runtime stages exist in `PipelineTrace.stages` but are **not surfaced** to the frontend

### 3.2 CRITICAL: Widgets Not Interleaved with Steps (Requirement §5)

**Current**: Widgets are sent as separate `new_message` events. Process state is sent as `__RX_STATE__` payloads. They are **separate streams** — the frontend renders all messages (including widgets) in one list, and the trace card as a separate overlay anchored to the user message.

**Required**: `steps → widget → next active step → next widget → final completion`

**Evidence**:
- `ChatView.tsx:642-668` — Messages and trace card are rendered separately
- `RequestTraceCardView` is rendered either inline (anchored to user message) or at the bottom — not interleaved between widgets
- `widget_assembly.py:52-59` — Emits `send_request_state` then `send_widget` sequentially, but the frontend doesn't interleave them

### 3.3 HIGH: Duplicate Status / Completion Messages (Requirement §7)

**Current**: Multiple sources of truth create duplication:

1. `send_request_state()` calls `send_process_state()` — both emit events
2. `finalCompletion` is built in `send_process_state()` AND `finalSummaryLines()` in frontend
3. The backend sends "Dashboard ready" as a stage, AND the frontend derives "Dashboard ready" in `finalSummaryLines()`
4. `compactStatus` is computed both in backend (`_process_compact_status`) AND frontend (`compactStatusFromStage`)
5. `taskHeader` is computed both in backend (`_process_task_header`) AND frontend (`deriveTaskHeader`)

**Evidence**:
- `state_emitters.py:280-310` — Backend compact status derivation
- `trace-helpers.tsx:50-61` — Frontend compact status derivation (same logic, different code)
- `trace-helpers.tsx:31-48` — Frontend task header derivation
- `state_emitters.py:303-310` — Backend task header derivation
- `RequestTraceCard.tsx:24-31` — Frontend re-derives finalCompletion if backend didn't send it
- `RequestTraceCard.tsx:36-44` — Frontend generates compactThinkingLine from scratch if backend status doesn't start with a verb

### 3.4 HIGH: No Agent Visibility (Requirement §9)

**Current**: No agent activity is surfaced to the frontend. The `AgentOrchestrator` runs agents (technical, onchain_flow, sentiment_news, execution_decision, coordinator) but their execution is invisible.

**Required**: Show real agent names and activity when agents are running:
- "2 agents running"
- "Trend Agent"
- "Whale Agent"

**Evidence**:
- `ProcessStateEvent` in `runtime.ts` has no `agents` or `agentActivity` field
- `AgentOrchestrator` tracks `AgentResult` objects with agent names but doesn't emit them as process events
- No agent-related fields in `RequestTraceCard` type

### 3.5 MEDIUM: Completion Renders as Separate Empty Message (Requirement §8)

**Current**: The "done" process_state event comes as an `__RX_STATE__` payload. The `RequestTraceCardView` handles `status === "done"` by showing a minimal card. However, the summary text is sent as a **separate** `bus.ask_action()` or `bus.send_message()` call, creating a separate message bubble.

**Required**: One clean completion, no separate empty message, no hanging process statuses.

**Evidence**:
- `dashboard_service.py:37-47` — `bus.ask_action(summary_text, actions)` creates a separate message
- `dashboard_service.py:48-54` — Then `send_request_state("Dashboard ready", status="done")` creates the completion trace
- These are two separate events that render as two separate UI elements

### 3.6 MEDIUM: Wording Not "Product-Style" (Requirement §6)

**Current**: Step labels are generic technical terms:
- "Collecting market context"
- "Building dashboard widgets"
- "Preparing final summary"

**Required**: RateXAI product vocabulary:
- "Alpha Snapshot"
- "Market Pulse"
- "Whale Pressure"
- "Risk View"
- "Trade Setup"
- "Decision Trace"

**Evidence**:
- `constants.py:13-38` — STAGE_LABELS are all technical
- `constants.py:53-178` — _PROCESS_STANDARD uses generic verbs

### 3.7 MEDIUM: Frontend Re-Derives Backend Logic (Requirement §2)

**Current**: The frontend independently computes:
- `compactStatusFromStage()` — same as backend `_process_compact_status()`
- `deriveTaskHeader()` — same as backend `_process_task_header()`
- `widgetAssemblyStates()` — same as backend `_process_widget_states()`
- `finalSummaryLines()` — same as backend `finalCompletion`

**Required**: Frontend should be a **pure renderer** of backend process state. Backend is the single source of truth.

### 3.8 LOW: LLM-Generated Compact Status Is Fragile

**Current**: `state_emitters.py:400-423` — If `mcp.has_llm_research`, it calls `mcp.generate_process_update()` with a 1.2s timeout to generate a "smarter" compact status line. This is:
- Slow (adds latency to every step emission)
- Unreliable (timeout-based)
- Not cached effectively (grows unbounded before pruning)

**Required**: Compact status should come from a controlled vocabulary, not from an LLM call during process emission.

---

## 4. Implementation Plan

### Phase 1: Backend — Runtime-Driven Process Events

**Goal**: Make process_state events reflect real runtime state, not static definitions.

#### 1.1 New `ProcessStep` Model

Create `chat/process_step.py`:

```python
@dataclass
class ProcessStep:
    id: str                     # unique step id
    label: str                  # user-facing label (RateXAI vocabulary)
    status: str                 # "active" | "completed" | "skipped"
    started_at: str             # ISO timestamp
    completed_at: str | None    # ISO timestamp
    agent_name: str | None      # e.g. "Trend Agent", "Whale Agent"
    widget_type: str | None     # widget produced by this step, if any
    detail: str | None          # optional detail line

@dataclass
class ProcessFlow:
    request_id: str
    request_kind: str
    asset_symbol: str
    task_header: str
    steps: list[ProcessStep]    # ordered list, always one active
    agents_active: list[str]    # names of currently running agents
    status: str                 # "active" | "done" | "failed" | "stopped"
    completion_summary: str | None
```

#### 1.2 Vocabulary Module

Create `chat/process_vocabulary.py`:

```python
# Runtime-driven labels — only used when emitting real stages
STEP_VOCABULARY = {
    # Stage ID → (Action verb, Product noun)
    "quick_stats":     ("Checking",     "Alpha Snapshot"),
    "market_mood":     ("Analyzing",    "Market Pulse"),
    "flow_pressure":   ("Scanning",     "Flow Pressure"),
    "levels":          ("Mapping",      "Price Levels"),
    "indicators":      ("Reading",      "Technical Signals"),
    "whale_tracker":   ("Tracking",     "Whale Pressure"),
    "snapshot":        ("Building",     "Market Context"),
    "trade_plan":      ("Preparing",    "Trade Setup"),
    "risk":            ("Validating",   "Risk View"),
    "execution":       ("Finalizing",   "Execution View"),
    "summary":         ("Preparing",    "Decision Trace"),
    "narrative_pulse": ("Scanning",     "Narrative Pulse"),
    "portfolio":       ("Reviewing",    "Portfolio View"),
    "token_onchain":   ("Checking",     "Token Safety"),
    "global_feed":     ("Scanning",     "Global Feed"),
    "btc_analysis":    ("Analyzing",    "BTC Deep Dive"),
}

AGENT_DISPLAY_NAMES = {
    "technical":           "Trend Agent",
    "onchain_flow":        "Whale Agent",
    "sentiment_news":      "Sentiment Agent",
    "execution_decision":  "Risk Agent",
    "coordinator":         "Coordinator",
    "composite":           "Analysis Agent",
}

def step_label(stage_id: str, phase: str = "active") -> str:
    verb, noun = STEP_VOCABULARY.get(stage_id, ("Processing", stage_id))
    if phase == "completed":
        return noun  # Just the noun for completed steps
    return f"{verb} {noun}"

def agent_display_name(agent_id: str) -> str:
    return AGENT_DISPLAY_NAMES.get(agent_id, agent_id.replace("_", " ").title())
```

#### 1.3 Refactor `send_process_state` → `emit_process_step`

Replace the monolithic `send_process_state` with a step-based emitter:

```python
async def emit_process_step(
    *,
    request_id: str,
    step_id: str,
    step_status: str,        # "active" | "completed"
    request_kind: str = "",
    asset_symbol: str = "",
    agents_active: list[str] | None = None,
    widget_type: str | None = None,
    completion_summary: str | None = None,
) -> None:
    """Emit a single step transition in the process flow."""
```

This emits a new `process_step` event type:

```json
{
  "event": "process_step",
  "requestId": "abc123",
  "requestKind": "dashboard",
  "assetSymbol": "BTC",
  "step": {
    "id": "market_mood",
    "label": "Analyzing Market Pulse",
    "status": "active"
  },
  "completedSteps": [
    {"id": "quick_stats", "label": "Alpha Snapshot", "status": "completed"}
  ],
  "agentsActive": ["Trend Agent", "Whale Agent"],
  "taskHeader": "Building Dashboard for BTC",
  "overallStatus": "active",
  "completionSummary": null
}
```

#### 1.4 Wire Into Workflows

Modify `activities/widget_assembly.py` and each workflow to emit real runtime steps:

```python
# Before each pipeline stage
await emit_process_step(
    request_id=request_id,
    step_id="quick_stats",
    step_status="active",
    request_kind="dashboard",
    asset_symbol=symbol,
)

# After stage completes + widget sent
await emit_process_step(
    request_id=request_id,
    step_id="quick_stats",
    step_status="completed",
    request_kind="dashboard",
    asset_symbol=symbol,
    widget_type="QUICK_STATS",  # signals: widget appeared here
)
```

#### 1.5 Wire Agent Visibility from Orchestrator

Modify `agents/orchestrator.py` `_parallel_fetch`:

```python
async def _parallel_fetch(self, plan, trace, tasks, *, emit_fn=None):
    # Before parallel execution, emit agent visibility
    if emit_fn:
        agents = [agent_display_name(k) for k in tasks.keys()]
        await emit_fn(agents_active=agents)

    results = await asyncio.gather(...)

    # After each completes, update
    if emit_fn:
        await emit_fn(agents_active=[])
```

#### 1.6 Remove Static Step Definitions

- Remove `_PROCESS_STANDARD` from `constants.py` (or keep as fallback only)
- Remove `_process_steps()`, `_process_widget_states()`, `_process_compact_status()` from `state_emitters.py`
- Remove LLM compact status generation (the `mcp.generate_process_update` call)

### Phase 2: Frontend — Pure Renderer of Process Flow

**Goal**: Frontend renders exactly what backend sends, no independent derivation.

#### 2.1 New Event Type: `ProcessStepEvent`

Add to `types/runtime.ts`:

```typescript
export interface ProcessStepPayload {
  id: string;
  label: string;
  status: "active" | "completed" | "skipped";
  agentName?: string;
  widgetType?: string;
}

export interface ProcessStepEvent {
  event: "process_step";
  requestId: string;
  requestKind: string;
  assetSymbol: string;
  step: ProcessStepPayload;
  completedSteps: ProcessStepPayload[];
  agentsActive: string[];
  taskHeader: string;
  overallStatus: "active" | "done" | "failed" | "stopped";
  completionSummary?: string;
}
```

#### 2.2 New Hook: `useProcessFlow`

Replace `useRequestTraces` with `useProcessFlow`:

```typescript
export interface ProcessFlowState {
  requestId: string;
  taskHeader: string;
  activeStep: ProcessStepPayload | null;
  completedSteps: ProcessStepPayload[];
  agentsActive: string[];
  overallStatus: string;
  completionSummary: string | null;
  anchorMessageId: string | null;
}

export function useProcessFlow(
  stateEvents: StateEvent[],
  activeCoin: string,
  visibleMessages: FlatMessage[],
): ProcessFlowState | null {
  // Pure reducer — no independent logic, just fold events
}
```

#### 2.3 New Component: `ProcessFlowCard`

Replace `RequestTraceCard` with `ProcessFlowCard`:

```
┌──────────────────────────────────────────┐
│ ● Building Dashboard for BTC             │  ← taskHeader
│                                          │
│ ✓ Alpha Snapshot                         │  ← completed step
│ ✓ Market Pulse                           │  ← completed step
│ → Tracking Whale Pressure                │  ← active step
│                                          │
│ ⚡ 2 agents: Trend Agent, Whale Agent    │  ← agent visibility
│                                          │
│ [▸ Show history]                         │  ← expandable
└──────────────────────────────────────────┘
```

Completion state:

```
┌──────────────────────────────────────────┐
│ ✓ Dashboard ready — 6 widgets built      │  ← single clean completion
└──────────────────────────────────────────┘
```

#### 2.4 Interleaved Rendering in ChatView

Modify ChatView to interleave process steps and widgets:

```tsx
// New rendering approach:
// 1. User message
// 2. ProcessFlowCard (anchored to user message)
// 3. Widgets appear as they arrive — ProcessFlowCard continues BELOW latest widget
// 4. Final completion card

{visibleMessages.map((msg) => (
  <React.Fragment key={msg.id}>
    <MessageBubble message={msg} />
    {/* If this is the anchor message, render current process state */}
    {flow?.anchorMessageId === msg.id && flow.overallStatus === "active" && (
      <ProcessFlowCard flow={flow} />
    )}
  </React.Fragment>
))}

{/* If process continues after last widget, show active step below */}
{flow?.overallStatus === "active" && lastWidgetRendered && (
  <ProcessFlowCard flow={flow} position="bottom" />
)}
```

#### 2.5 Remove Frontend Derivation Logic

Delete or deprecate:
- `trace-helpers.tsx` — `compactStatusFromStage`, `deriveTaskHeader`, `widgetAssemblyStates`, `finalSummaryLines`
- `useRequestTraces.ts` — replace entirely with `useProcessFlow`
- `RequestTraceCard.tsx` — replace with `ProcessFlowCard`

### Phase 3: Anti-Duplication & Clean Completion

**Goal**: One meaning shown once. Clean completion. No garbage.

#### 3.1 Backend: Single Emit Path

- Remove dual `send_request_state` → `send_process_state` chain
- Single emitter: `emit_process_step()` only
- `send_request_state` becomes a thin wrapper for backward compat (emits process_step internally)

#### 3.2 Backend: Completion Gate

- Completion emitted **once** as the final `emit_process_step` with `overallStatus: "done"`
- Remove separate "Dashboard ready" text message
- Summary text included in `completionSummary` field of the process event
- No separate `bus.send_message()` for completion

#### 3.3 Frontend: Dedup in Reducer

- `useProcessFlow` reducer: last event per requestId wins
- No independent `finalSummaryLines` computation
- If `overallStatus === "done"`, render `completionSummary` and nothing else

#### 3.4 Remove Garbage Patterns

| Pattern to Remove | Location | Fix |
|---|---|---|
| "Dashboard ready" as separate message | `dashboard_service.py:48-54` | Include in process_step completion |
| `bus.ask_action(summary)` as separate bubble | All service handlers | Fold into completion card or final message only |
| LLM compact status during emit | `state_emitters.py:400-423` | Remove — use vocabulary module |
| Frontend `compactThinkingLine` generation | `RequestTraceCard.tsx:36-44` | Remove — use backend label |
| Frontend `finalSummaryLines` | `trace-helpers.tsx:92-99` | Remove — use backend completionSummary |

### Phase 4: Universalization

**Goal**: Process layer works for all scenarios, not just dashboard.

#### 4.1 Per-Scenario Step Definitions (Runtime)

Each workflow defines its steps at runtime based on what it actually does:

```python
# workflows/dashboard_workflow.py
DASHBOARD_STEPS = [
    ("quick_stats", "QUICK_STATS"),
    ("market_mood", "MARKET_MOOD"),
    ("flow_pressure", "FLOW_PRESSURE"),
    ("levels", "LEVELS"),
    ("indicators", "INDICATORS"),
    ("whale_tracker", "WHALE_TRACKER"),
]

# Only emitted if the step actually executes
for step_id, widget_type in DASHBOARD_STEPS:
    payload = run.widget_payloads.get(widget_type)
    if payload is None:
        continue
    await emit_process_step(step_id=step_id, step_status="active", ...)
    # render + send widget
    await emit_process_step(step_id=step_id, step_status="completed", widget_type=widget_type, ...)
```

#### 4.2 Generic Workflow Helper

Create `activities/process_flow.py`:

```python
@asynccontextmanager
async def process_flow(request_id, request_kind, asset_symbol):
    """Context manager for a complete process flow."""
    yield FlowEmitter(request_id, request_kind, asset_symbol)
    # Auto-emit completion on clean exit
    # Auto-emit failure on exception
```

#### 4.3 Scenario Coverage

All 25+ template handlers use the same process flow:

| Scenario | Steps (runtime) | Agents | Widgets |
|---|---|---|---|
| dashboard | quick_stats → mood → flow → levels → indicators → whales | technical, onchain_flow, sentiment_news | 6 widgets |
| analyze | context → trend → onchain → mood → summary | technical, onchain_flow | 1-2 widgets |
| trade_setup / pre_trade | snapshot → plan → risk → setup | coordinator, execution_decision | 2-3 widgets |
| sentiment | mood → widget | sentiment_news | 1 widget |
| whale_tracker | whale → widget | onchain_flow | 1 widget |
| risk_overview | portfolio → risk | execution_decision | 1 widget |
| daily_alpha | mood → narrative → feed | sentiment_news | 3 widgets |
| portfolio / rebalance | portfolio → risk → plan | execution_decision | 1-2 widgets |
| orders / status | execution context → check | none (direct) | 0 widgets |
| general chat | thinking → response | none | 0 widgets |
| follow_up | review context → interpret | none | 0 widgets |

---

## 5. File Map

### New Files

| File | Purpose |
|---|---|
| `chat/process_step.py` | ProcessStep, ProcessFlow models |
| `chat/process_vocabulary.py` | RateXAI vocabulary for step labels + agent display names |
| `activities/process_flow.py` | FlowEmitter context manager + helpers |
| `frontend-vike/src/types/process.ts` | ProcessStepEvent, ProcessFlowState types |
| `frontend-vike/src/hooks/useProcessFlow.ts` | Pure reducer hook for process state |
| `frontend-vike/src/components/ProcessFlowCard.tsx` | New step-based process card component |

### Modified Files

| File | Changes |
|---|---|
| `chat/handlers/state_emitters.py` | Add `emit_process_step()`, keep `send_request_state` as thin wrapper |
| `chat/handlers/constants.py` | Deprecate `_PROCESS_STANDARD`, keep for backward compat |
| `chat/message_bus.py` | No changes needed (transport is agnostic) |
| `activities/widget_assembly.py` | Use `emit_process_step()` instead of `send_request_state()` |
| `workflows/dashboard_workflow.py` | Wire process_flow steps |
| `workflows/analysis_workflow.py` | Wire process_flow steps |
| `workflows/trade_plan_workflow.py` | Wire process_flow steps |
| `workflows/compare_workflow.py` | Wire process_flow steps |
| `workflows/rebalance_workflow.py` | Wire process_flow steps |
| `agents/orchestrator.py` | Emit agent visibility events |
| `frontend-vike/src/types/runtime.ts` | Add ProcessStepEvent to RuntimeEvent union |
| `frontend-vike/src/hooks/useRuntimeState.ts` | Handle `process_step` events |
| `frontend-vike/src/components/ChatView.tsx` | Replace RequestTraceCard with ProcessFlowCard, interleaved rendering |
| All `chat/services/*.py` handlers | Migrate to `emit_process_step()` |

### Deprecated/Removed Files

| File | Action |
|---|---|
| `frontend-vike/src/components/RequestTraceCard.tsx` | Replace with ProcessFlowCard |
| `frontend-vike/src/hooks/useRequestTraces.ts` | Replace with useProcessFlow |
| `frontend-vike/src/lib/trace-helpers.tsx` | Remove (logic moved to backend vocabulary) |

---

## 6. Migration Strategy

### Phase 1 → 2 → 3 → 4 (Sequential)

**Phase 1** (Backend — 3-5 days):
1. Create `process_step.py`, `process_vocabulary.py`, `process_flow.py`
2. Add `emit_process_step()` to `state_emitters.py`
3. Wire dashboard workflow as proof-of-concept
4. Backend emits **both** old `process_state` and new `process_step` events (dual-write)
5. Test with existing frontend (old events still work)

**Phase 2** (Frontend — 3-5 days):
1. Add `ProcessStepEvent` type
2. Build `useProcessFlow` hook
3. Build `ProcessFlowCard` component
4. Wire into ChatView with interleaved rendering
5. Frontend handles **both** old and new events (graceful degradation)

**Phase 3** (Anti-duplication — 2-3 days):
1. Remove duplicate completion messages from service handlers
2. Remove LLM compact status generation
3. Remove frontend derivation logic
4. Remove dual-write — backend emits only `process_step`

**Phase 4** (Universalization — 3-5 days):
1. Wire all 25+ template handlers through `process_flow`
2. Wire agent visibility in orchestrator
3. Remove deprecated files and code paths
4. Full integration test across all scenarios

### Backward Compatibility

During migration:
- Backend dual-writes old + new events
- Frontend handles both event types
- Old components stay until new ones are proven
- Feature flag: `PROCESS_V2=true` to enable new path

---

## 7. Acceptance Criteria

### Must Pass (from requirements)

- [ ] **§1** Process layer is universal — works for all 25+ template handlers
- [ ] **§2** Steps are runtime-driven — only show what actually executes
- [ ] **§2** No fake thinking, no fake progress, no simulated steps
- [ ] **§3** One request = one process flow (task header → active step → completed steps → widgets → completion)
- [ ] **§4** Exactly one active step at any time; completed steps above as history
- [ ] **§5** Widgets appear inline during process flow, not batched at end
- [ ] **§5** Process continues below widget if work is still in progress
- [ ] **§6** Wording uses RateXAI product vocabulary (Alpha Snapshot, Market Pulse, etc.)
- [ ] **§7** No duplicate statuses — one meaning shown once
- [ ] **§7** No repeated "ready" messages
- [ ] **§8** Clean completion — one final state, one short summary, no trailing garbage
- [ ] **§9** Agent activity visible when agents are running (real, not fake)
- [ ] **§10** Works across: dashboard, analyze, setup, orders, risk, portfolio, rebalance, follow-up, general chat, mixed-context
- [ ] **§11** Modular, extensible — adding a new scenario only requires defining runtime steps
- [ ] **§12** End-to-end: user sends → clean flow → one active step → completed history → widgets inline → agents visible → one clean completion

### Performance Criteria

- [ ] Step emission adds < 5ms per step (no LLM calls during emit)
- [ ] Frontend reducer is O(n) in events, no redundant re-renders
- [ ] No extra Socket.IO round-trips (step events are lightweight)

### Regression Criteria

- [ ] All existing 25+ template handlers work without breaking
- [ ] Coin switching + hydration still works correctly
- [ ] Credits, billing, settings state still flows correctly
- [ ] Setup tracker, execution rail still work
- [ ] Pipeline summary still emitted for observability
