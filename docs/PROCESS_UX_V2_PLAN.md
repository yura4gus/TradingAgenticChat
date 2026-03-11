# Process UX V2 — Полный аудит и план доработки

> Документ содержит результаты аудита текущего состояния и детальный план реализации 10 пунктов требований по process history, billing, animation, setup UX и layout discipline.

---

## Оглавление

1. [Аудит текущего состояния](#аудит-текущего-состояния)
2. [GAP-анализ: что есть vs что нужно](#gap-анализ)
3. [План реализации по пунктам](#план-реализации)
4. [Архитектурные решения](#архитектурные-решения)
5. [Порядок работ и зависимости](#порядок-работ)
6. [Файлы затрагиваемые изменениями](#файлы)

---

## Аудит текущего состояния

### 1. Process Flow (как работает сейчас)

**Backend:**
- `chat/process_step.py` — `ProcessFlow` + `ProcessStep` dataclass-модели
- `activities/process_flow.py` — `FlowEmitter` context manager, автоматически оборачивает каждый запрос
- `chat/handlers/state_emitters.py` — `emit_process_step_event()` отправляет `process_step` event через Socket.IO
- Каждый шаг имеет: `id`, `label`, `status` (active/completed/skipped), `started_at`, `completed_at`, `agent_name`, `widget_type`
- Flow payload: `requestId`, `requestKind`, `assetSymbol`, `step`, `completedSteps`, `agentsActive`, `taskHeader`, `overallStatus`, `completionSummary`

**Frontend:**
- `ProcessFlowCard.tsx` — рендерит live progress:
  - `ActiveFlowCard` — показывает последние 2 completed steps + active step, toggle для показа полной истории
  - `DoneFlowCard` — одна строка "X ready" с количеством шагов
  - `FailedFlowCard` / `StoppedFlowCard`
  - `ProcessLiveIndicator` — пульсирующая точка + label текущего шага ниже виджетов

**Хранение:**
- `CoinSession.state_events` — буфер последних 160 событий (включая `process_step`)
- `CoinSession.process_traces` — per-request trace dict с stages/status/progress
- На `complete_request()` — intermediate events удаляются, остается только финальный `done` event
- **НЕ сохраняется:** полный process record с шагами, sources, widgets, agents, cost, duration

### 2. Billing / Cost (как работает сейчас)

**Backend:**
- `credits/manager.py` — `CreditManager` с фиксированными `CreditCost` enum:
  - BASIC=1, STANDARD_LOW=2, STANDARD=3, ADVANCED=5, PREMIUM=10, FREE=0
- `chat/billing.py` — `run_billed()` flow: authorize → execute → charge → emit → ledger
- Ledger entry: `event_type`, `task_type`, `source`, `amount`, `cost`, `balance_before`, `balance_after`, `tier`
- Idempotency через `billing_charge_keys` в сессии

**Frontend:**
- `BillingPanel.tsx` — таблица billing events с фильтрами (source, task, charged only)
- Credits показываются в header: `Credits: {balance}`
- Command costs показываются в `HotCommands` hints

**Проблемы:**
- Cost фиксированный per task_type, НЕ зависит от реальной работы pipeline
- Нет tracking: сколько LLM calls, сколько tokens, сколько agents, сколько data providers
- Billing не является частью process record — живет отдельно
- Нет суммарного cost per request

### 3. Sources / Data Providers (как работает сейчас)

**Backend:**
- `_widget_sources()` в `state_emitters.py` — извлекает `data_source` из widget payloads
- `CardMeta` в `models/widgets.py` — поля `source_count`, `data_source`, `confidence`, `updated_ago`
- `send_pipeline_summary()` — отправляет `widgetSources` dict + `stageMetricsMs` + `widgetCompleteness`
- MCP providers: `technical_provider`, `sentiment_provider`, `onchain_provider`, `price_fetcher`

**Frontend:**
- `PipelineSummary.tsx` — показывает summary pipeline run
- Sources не отображаются в chat history
- Нет explainable trail: какие data providers вызывались, live vs demo, freshness

### 4. Active Setups (как работает сейчас)

**Backend:**
- `chat/setup_manager.py` — state machine для trade setups
- `send_setup_state()` — emit setup_state event со всеми активными setups
- Persisted в `CoinSession.trade_setups`

**Frontend:**
- `SetupTracker.tsx` — **ФИКСИРОВАННЫЙ блок** между `<main>` и `<ChatInput>`
- Всегда видим когда есть active setups
- Содержит: planId, status, asset, side, entry/target/SL/risk/RR, action buttons
- **Проблема:** дублирует setup widget в chat flow + занимает фиксированное пространство

### 5. Layout / Пространство (как работает сейчас)

**Текущий стек ниже `<main>` (все фиксированное):**
```
<main> (scrollable messages area)
<SetupTracker />          ← фиксированный, съедает место
<PipelineSummary />       ← фиксированный
<ExecutionRail />         ← фиксированный (buy/sell presets)
<HotCommands />           ← фиксированный (command buttons)
<ChatInput />             ← фиксированный
```

**Проблема:** 4-5 фиксированных блоков ниже чата съедают значительное пространство. Setup + Pipeline Summary + Execution Rail + HotCommands + Input = ~200-300px фиксированной высоты.

### 6. Анимации (как работает сейчас)

- `ProcessFlowCard`: CSS класс `rx-process-flow__dot--active` — предположительно пульсация через CSS animation
- `ProcessLiveIndicator`: `rx-process-flow__live-dot` — пульсирующая точка
- `StepLine`: `is-active` / `is-done` CSS классы — стрелка (→) vs галочка (✓)
- **Нет:** shimmer, sliding gradient, glow, moving dot на активном шаге
- Анимации минимальные, process ощущается статично

---

## GAP-анализ

| # | Требование | Текущее состояние | GAP |
|---|-----------|-------------------|-----|
| 1 | Process history впечатывается в чат | Process events живут только в runtime, после completion остается одна строка "X ready" | **CRITICAL** — нужен полный process record block |
| 2 | Unified request result block | Нет unified блока — ответ, виджеты, process, billing разбросаны | **CRITICAL** — нужна структура Result/Process/Sources/Widgets/Cost/Time |
| 3 | Sources видны в истории | Sources есть в pipeline_summary event, но не в chat history | **HIGH** — нужен sources section в process record |
| 4 | Dynamic billing per request | Cost фиксированный per task_type, не зависит от реальной работы | **HIGH** — нужен request-based cost model |
| 5 | Unified process record | Нет единой структуры — лог/billing/sources/widgets разделены | **CRITICAL** — нужен unified per-request record |
| 6 | Animation active process step | Только пульсация точки и стрелка, слишком статично | **MEDIUM** — нужны shimmer/glow/pulse анимации |
| 7 | Active Setups не фиксировать | SetupTracker — фиксированный блок между main и input | **HIGH** — нужно убрать фиксированный блок |
| 8 | Нет дублирования setup state | Setup widget в чате + SetupTracker фиксированный = дубль | **HIGH** — один UX-path |
| 9 | Не расширять пространство над чатом | 4-5 fixed blocks ниже main | **MEDIUM** — layout discipline |
| 10 | Финальная интеграция | Все пункты выше требуют единой переработки | **CRITICAL** |

---

## План реализации

### Phase 1: Process Record Model (Backend)

**Цель:** создать единую модель `RequestRecord` которая агрегирует все данные per request.

#### 1.1. Новый файл: `chat/request_record.py`

```python
@dataclass
class RequestRecord:
    """Unified record of a completed request — persisted in chat history."""
    request_id: str
    request_kind: str
    asset_symbol: str
    task_header: str

    # Process trail
    steps: list[ProcessStep]           # все выполненные шаги
    agents_used: list[str]             # какие агенты реально работали
    status: str                        # done / failed / stopped

    # Sources
    sources: list[SourceRecord]        # какие data providers использовались
    data_mode: str                     # "live" / "demo" / "mixed"

    # Widgets
    widgets_built: list[str]           # типы построенных виджетов
    widget_completeness: dict[str, float]

    # Cost
    credits_charged: int
    cost_breakdown: CostBreakdown      # детальная разбивка

    # Timing
    started_at: str                    # ISO timestamp
    completed_at: str                  # ISO timestamp
    duration_ms: int                   # общая длительность
    stage_durations_ms: dict[str, int] # per-stage latency

    # Result
    completion_summary: str
    final_outcome: str

@dataclass
class SourceRecord:
    provider: str           # "mcp_technical" / "mcp_onchain" / "llm_claude" / etc.
    source_type: str        # "live" / "demo" / "cached" / "fallback"
    freshness: str          # "real-time" / "5m delay" / "cached 2h ago"
    calls_count: int
    tokens_used: int        # если LLM provider

@dataclass
class CostBreakdown:
    total_credits: int
    base_cost: int          # фиксированная часть за task_type
    llm_cost: int           # за LLM вызовы
    data_cost: int          # за data provider calls
    agent_cost: int         # за agent execution
    steps_count: int
    agents_count: int
    providers_count: int
    total_tokens: int
```

**Где создается:**
- В `FlowEmitter.finish()` — агрегирует данные из `ProcessFlow`, billing ledger, pipeline summary
- Сохраняется в `CoinSession.request_records: list[RequestRecord]` (max 50)

#### 1.2. Модифицировать: `activities/process_flow.py`

- `FlowEmitter` получает ссылку на source tracker и billing context
- При `finish()` — собирает `RequestRecord` и эмитит `request_record` event
- Record сохраняется в CoinSession для hydration

#### 1.3. Модифицировать: `chat/handlers/state_emitters.py`

- Новый `emit_request_record()` — отправляет финальный record в frontend
- Новый `send_request_record_state()` — для hydration при переключении монеты

#### 1.4. Модифицировать: `runtime/session/models.py`

- `CoinSession` получает `request_records: list[dict]` (max 50)
- `append_request_record()` method

### Phase 2: Source Tracking (Backend)

**Цель:** трекать какие sources использовались в каждом запросе.

#### 2.1. Модифицировать: `mcp_bus/orchestrator.py`

- Каждый вызов провайдера записывает в thread-local/context-var:
  - provider name
  - source type (live/demo/cached)
  - response time
  - data freshness
  - tokens used (для LLM)

#### 2.2. Новый файл: `chat/source_tracker.py`

```python
class SourceTracker:
    """Per-request source usage tracker (context-var based)."""

    def record_call(self, provider: str, source_type: str,
                    latency_ms: int, tokens: int = 0) -> None: ...

    def get_sources(self) -> list[SourceRecord]: ...
    def get_data_mode(self) -> str: ...  # live/demo/mixed
```

#### 2.3. Интегрировать в pipeline

- `mcp_bus/*_provider.py` — каждый provider вызывает `source_tracker.record_call()`
- `llm/provider.py` — LLM calls записывают tokens used
- `agents/base.py` — agent execution записывает agent involvement

### Phase 3: Dynamic Billing (Backend)

**Цель:** billing привязан к реальной работе pipeline, а не к фиксированной цене.

#### 3.1. Модифицировать: `credits/manager.py`

Новый метод:
```python
def calculate_dynamic_cost(
    self,
    task_type: str,
    sources: list[SourceRecord],
    steps_count: int,
    agents_count: int,
) -> CostBreakdown:
    """Calculate cost based on actual pipeline work."""
    base = self.get_task_cost(task_type).value
    llm_cost = sum(s.tokens_used // 1000 for s in sources if s.source_type == "llm")
    data_cost = sum(1 for s in sources if s.source_type == "live")
    agent_cost = agents_count
    total = base + llm_cost + data_cost + agent_cost
    return CostBreakdown(
        total_credits=total,
        base_cost=base,
        llm_cost=llm_cost,
        data_cost=data_cost,
        agent_cost=agent_cost,
        steps_count=steps_count,
        agents_count=agents_count,
        providers_count=len(sources),
        total_tokens=sum(s.tokens_used for s in sources),
    )
```

#### 3.2. Модифицировать: `chat/billing.py`

- `run_billed()` принимает optional `source_tracker` parameter
- При charge — использует `calculate_dynamic_cost()` если tracker доступен
- Cost breakdown включается в ledger entry metadata

#### 3.3. Отображение пользователю

- В `request_record` event отправляется compact cost summary:
  ```json
  {
    "totalCredits": 5,
    "summary": "2 agents + 3 widgets + live data",
    "totalTokens": 1240
  }
  ```

### Phase 4: Process Record UI (Frontend)

**Цель:** после завершения запроса в чате остается collapsible process record block.

#### 4.1. Новый компонент: `RequestRecordCard.tsx`

```tsx
interface RequestRecordProps {
  record: RequestRecord;
  defaultExpanded?: boolean;
}

function RequestRecordCard({ record, defaultExpanded = false }: RequestRecordProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  return (
    <div className="rx-request-record">
      {/* Compact view (always visible) */}
      <div className="rx-request-record__compact" onClick={() => setExpanded(!expanded)}>
        <span className="rx-request-record__status-dot" />
        <span className="rx-request-record__title">{record.taskHeader}</span>
        <span className="rx-request-record__meta">
          {record.steps.length} steps • {record.widgetsBuilt.length} widgets •
          {record.durationMs < 1000 ? `${record.durationMs}ms` : `${(record.durationMs/1000).toFixed(1)}s`} •
          {record.creditsCharged} cr
        </span>
        <span className="rx-request-record__chevron">{expanded ? '▾' : '▸'}</span>
      </div>

      {/* Expanded view */}
      {expanded && (
        <div className="rx-request-record__details">
          <section className="rx-request-record__section">
            <h4>Steps</h4>
            <ul>{record.steps.map(step => <li key={step.id}>✓ {step.label}</li>)}</ul>
          </section>

          <section className="rx-request-record__section">
            <h4>Sources</h4>
            <ul>{record.sources.map(src => (
              <li key={src.provider}>
                {src.provider} — {src.sourceType} ({src.freshness})
                {src.tokensUsed > 0 && ` • ${src.tokensUsed} tokens`}
              </li>
            ))}</ul>
          </section>

          <section className="rx-request-record__section">
            <h4>Agents</h4>
            <span>{record.agentsUsed.join(', ') || 'None'}</span>
          </section>

          <section className="rx-request-record__section">
            <h4>Cost</h4>
            <span>{record.costBreakdown.totalCredits} credits</span>
            <span className="rx-request-record__cost-detail">
              {record.costBreakdown.summary}
            </span>
          </section>

          <section className="rx-request-record__section">
            <h4>Duration</h4>
            <span>{(record.durationMs/1000).toFixed(1)}s total</span>
          </section>
        </div>
      )}
    </div>
  );
}
```

#### 4.2. Модифицировать: `ChatView.tsx`

- После виджетов и process flow card — показывать `RequestRecordCard` для completed requests
- Record привязывается к request через `requestId` → anchor к user message

#### 4.3. Модифицировать: `ProcessFlowCard.tsx`

- `DoneFlowCard` заменяется на `RequestRecordCard` когда record доступен
- При отсутствии record — fallback на текущий compact DoneFlowCard

#### 4.4. Новый hook: `useRequestRecords.ts`

```tsx
function useRequestRecords(stateEvents: StateEvent[], activeToken: string) {
  // Собирает request_record events
  // Возвращает Map<requestId, RequestRecord>
  // Hydration: восстанавливает records при переключении монеты
}
```

### Phase 5: Process Animation (Frontend CSS)

**Цель:** живая, но ненавязчивая анимация на активном process step.

#### 5.1. Модифицировать CSS для `ProcessFlowCard`

```css
/* Pulsing dot on active step */
.rx-process-flow__dot--active {
  animation: rx-pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
}

@keyframes rx-pulse {
  0%, 100% { opacity: 1; box-shadow: 0 0 0 0 rgba(99, 179, 237, 0.4); }
  50% { opacity: 0.8; box-shadow: 0 0 0 6px rgba(99, 179, 237, 0); }
}

/* Shimmer on active step label */
.rx-process-flow__step.is-active .rx-process-flow__step-label {
  background: linear-gradient(
    90deg,
    var(--text-primary) 0%,
    var(--accent-blue) 50%,
    var(--text-primary) 100%
  );
  background-size: 200% 100%;
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  animation: rx-shimmer 2.5s ease-in-out infinite;
}

@keyframes rx-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

/* Subtle glow on active step mark */
.rx-process-flow__step.is-active .rx-process-flow__step-mark {
  text-shadow: 0 0 8px rgba(99, 179, 237, 0.6);
  animation: rx-glow 1.5s ease-in-out infinite alternate;
}

@keyframes rx-glow {
  0% { text-shadow: 0 0 4px rgba(99, 179, 237, 0.3); }
  100% { text-shadow: 0 0 12px rgba(99, 179, 237, 0.7); }
}

/* Completed step — no animation, clean static state */
.rx-process-flow__step.is-done .rx-process-flow__step-label {
  -webkit-text-fill-color: initial;
  animation: none;
}
```

#### 5.2. Live indicator refinement

```css
.rx-process-flow__live-dot {
  animation: rx-live-pulse 1.5s ease-in-out infinite;
}

@keyframes rx-live-pulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.3); opacity: 0.7; }
}
```

### Phase 6: Setup UX Cleanup (Frontend)

**Цель:** убрать фиксированный SetupTracker, setup живет только в response flow.

#### 6.1. Модифицировать: `ChatView.tsx`

**Убрать:**
```tsx
// УДАЛИТЬ фиксированный блок
<SetupTracker setups={setupState.open} onAction={runSetupAction} disabled={commandsBusy} />
```

**Добавить:** компактный индикатор в header (если есть active setups):
```tsx
{setupState.open.length > 0 && (
  <button className="rx-chat__setup-indicator" onClick={() => setSetupPanelOpen(true)}>
    {setupState.open.length} active setup{setupState.open.length > 1 ? 's' : ''}
  </button>
)}
```

#### 6.2. Setup panel как popup/modal

```tsx
{setupPanelOpen && (
  <div className="rx-setup-panel-overlay" onClick={() => setSetupPanelOpen(false)}>
    <div className="rx-setup-panel" onClick={e => e.stopPropagation()}>
      <SetupTracker setups={setupState.open} onAction={runSetupAction} disabled={commandsBusy} />
    </div>
  </div>
)}
```

#### 6.3. Setup state в response flow

- Setup widget в чате = основной UX path
- Confirm/Execute action buttons — рядом с setup widget
- Active setup indicator в header — для быстрого доступа
- Popup panel — для детального просмотра

### Phase 7: Layout Discipline (Frontend)

**Цель:** минимизировать fixed area, не допускать расширения.

#### 7.1. Новый layout стек

```
<main> (scrollable messages area — максимальное пространство)
  ← messages
  ← widgets
  ← process records (inline, collapsible)
  ← action buttons (inline)

<footer className="rx-chat__footer"> (фиксированный, минимальный)
  <HotCommands />    ← compact row, collapsible
  <ChatInput />      ← always visible
</footer>
```

#### 7.2. Убрать из fixed area

| Компонент | Сейчас | Должно быть |
|-----------|--------|-------------|
| SetupTracker | fixed block | header indicator + popup |
| PipelineSummary | fixed block | inline в message flow или часть RequestRecord |
| ExecutionRail | fixed block | dropdown из ChatInput или inline actions |
| HotCommands | fixed block | compact collapsible row |

#### 7.3. ExecutionRail → интеграция в ChatInput

```tsx
// Вместо отдельного фиксированного блока:
<ChatInput
  onSend={handleSend}
  onStop={handleStop}
  executionPresets={hasStarted ? { onPreset: runExecutionPreset } : undefined}
/>
```

Presets показываются как dropdown/popover из ChatInput, а не как отдельный фиксированный блок.

---

## Архитектурные решения

### Event Flow (новый)

```
User Request
  ↓
FlowEmitter.start()
  ↓
SourceTracker.begin()           ← NEW
  ↓
Pipeline execution
  ├── step("quick_stats")       → emit process_step
  ├── mcp.get_price()           → source_tracker.record_call()    ← NEW
  ├── agent.analyze()           → source_tracker.record_call()    ← NEW
  ├── widget.render()           → emit widget
  └── step("market_mood")       → emit process_step
  ↓
FlowEmitter.finish()
  ↓
RequestRecord.build()           ← NEW: агрегация из flow + sources + billing
  ↓
emit("request_record", record)  ← NEW: frontend получает полный record
  ↓
CoinSession.append_record()     ← NEW: persisted для hydration
```

### Frontend State Flow (новый)

```
Socket.IO events
  ↓
useProcessFlow()        — live process state (active)
useRequestRecords()     — completed request records (persisted)    ← NEW
useRuntimeState()       — credits, setup, pipeline summary
  ↓
ChatView
  ├── Messages + Widgets (inline)
  ├── ProcessFlowCard (active request, inline)
  ├── RequestRecordCard (completed requests, inline, collapsible)  ← NEW
  ├── Setup indicator (header, compact)                            ← NEW
  └── ChatInput + HotCommands (footer, minimal)
```

### Data Persistence

```
RequestRecord хранится в:
  1. CoinSession.request_records (in-memory, max 50)
  2. Redis/Memory backend (per session)
  3. PostgreSQL (через chat_history append)
  4. Frontend localStorage (через coin cache)
```

---

## Порядок работ и зависимости

```
Phase 1: Process Record Model          ← фундамент, нужен первым
    ↓
Phase 2: Source Tracking                ← зависит от Phase 1 (SourceRecord)
    ↓
Phase 3: Dynamic Billing               ← зависит от Phase 2 (sources data)
    ↓
Phase 4: Process Record UI             ← зависит от Phase 1 (record model)
    ↓                                     параллельно с Phase 5
Phase 5: Process Animation             ← независимый (только CSS)
    ↓
Phase 6: Setup UX Cleanup              ← независимый
    ↓
Phase 7: Layout Discipline             ← зависит от Phase 6
```

**Параллелизация:**
- Phase 5 (Animation CSS) можно делать параллельно с любой фазой
- Phase 6 (Setup cleanup) можно начинать параллельно с Phase 3-4
- Phase 1-2-3 — строго последовательные (каждая зависит от предыдущей)

---

## Файлы затрагиваемые изменениями

### Новые файлы

| Файл | Phase | Назначение |
|------|-------|------------|
| `chat/request_record.py` | 1 | RequestRecord + SourceRecord + CostBreakdown модели |
| `chat/source_tracker.py` | 2 | Per-request source usage tracker |
| `frontend-vike/src/components/RequestRecordCard.tsx` | 4 | Collapsible process record UI |
| `frontend-vike/src/hooks/useRequestRecords.ts` | 4 | Hook для request records state |
| `frontend-vike/src/types/record.ts` | 4 | TypeScript типы для RequestRecord |

### Модифицируемые файлы

| Файл | Phase | Изменения |
|------|-------|-----------|
| `runtime/session/models.py` | 1 | CoinSession += `request_records` field |
| `activities/process_flow.py` | 1,2 | FlowEmitter += source tracker integration, record build |
| `chat/handlers/state_emitters.py` | 1 | += `emit_request_record()`, `send_request_record_state()` |
| `chat/process_step.py` | 1 | ProcessFlow += timing fields (`created_at` already exists) |
| `mcp_bus/orchestrator.py` | 2 | += source tracking calls |
| `mcp_bus/*_provider.py` (5 files) | 2 | += `source_tracker.record_call()` |
| `llm/provider.py` | 2 | += token tracking |
| `agents/base.py` | 2 | += agent involvement tracking |
| `credits/manager.py` | 3 | += `calculate_dynamic_cost()` |
| `chat/billing.py` | 3 | += dynamic cost integration |
| `frontend-vike/src/components/ChatView.tsx` | 4,6,7 | += RequestRecordCard, -= SetupTracker fixed, layout cleanup |
| `frontend-vike/src/components/ProcessFlowCard.tsx` | 4,5 | DoneFlowCard → RequestRecordCard fallback, CSS animations |
| `frontend-vike/src/components/SetupTracker.tsx` | 6 | Рефакторинг: popup mode |
| `frontend-vike/src/components/ChatInput.tsx` | 7 | += execution presets integration |

### CSS файлы

| Файл / Стили | Phase | Изменения |
|-------------|-------|-----------|
| Process flow CSS | 5 | pulse, shimmer, glow animations |
| Request record CSS | 4 | collapsible block styles |
| Setup panel CSS | 6 | popup/overlay styles |
| Layout CSS | 7 | footer compaction |

---

## Самая короткая версия плана

| # | Что делать | Phase | Priority |
|---|-----------|-------|----------|
| 1 | Создать `RequestRecord` модель (steps + sources + widgets + agents + cost + duration) | 1 | CRITICAL |
| 2 | Добавить `SourceTracker` — трекать все provider/LLM/agent calls per request | 2 | HIGH |
| 3 | Переделать billing: `calculate_dynamic_cost()` на основе реальной работы | 3 | HIGH |
| 4 | Создать `RequestRecordCard` — collapsible block в чате под каждым ответом | 4 | CRITICAL |
| 5 | Добавить CSS анимации: pulse + shimmer + glow на active step | 5 | MEDIUM |
| 6 | Убрать fixed `SetupTracker` → header indicator + popup panel | 6 | HIGH |
| 7 | Убрать fixed `PipelineSummary` → inline в RequestRecord | 7 | MEDIUM |
| 8 | Убрать fixed `ExecutionRail` → dropdown из ChatInput | 7 | MEDIUM |
| 9 | Compactify `HotCommands` — collapsible row | 7 | LOW |
| 10 | Hydration: request_records восстанавливаются при переключении монеты | 1,4 | HIGH |
