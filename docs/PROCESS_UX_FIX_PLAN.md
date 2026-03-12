# Process UX Fix Plan — Финальные правки по 9 кейсам

**Дата**: 2026-03-12
**Статус**: План
**Ветка**: `claude/audit-ux-process-doc-9QrXd`

---

## Корневая причина (ROOT CAUSE)

### Completion Gate блокирует ВСЕ активные process_step события

**Файл**: `chat/handlers/request_emitter.py:327`

```python
async def emit_process_step_event(flow: Any) -> None:
    ...
    cs = get_coin_session(asset_symbol)
    if not cs.is_request_active(flow.request_id) and flow.status != "done":
        return  # ← ВСЕ активные события блокируются!
```

**Цепочка**:
1. `process_flow()` в `activities/process_flow.py` создаёт `ProcessFlow` и вызывает `FlowEmitter.step()`
2. `FlowEmitter._emit()` → `emit_process_step_event(flow)`
3. Gate проверяет `cs.is_request_active(request_id)` → **FALSE**, потому что `process_flow` **никогда не вызывает** `cs.start_request(request_id)`
4. Для `flow.status != "done"` (т.е. active events) → `return` → **событие НЕ отправляется**
5. Только `flow.status == "done"` проходит через gate → фронт получает **только финальный done**

**Доказательство из console.log**:
```
stateEvents: 7 → processFlow is NULL   (0 process_step среди 7 событий)
stateEvents: 9 → processFlow: {status: 'done', steps: 8}  (единственный process_step = done)
```

Первые 7 stateEvents — это `asset_state`, `profile_state`, `credits_state`, `setup_state`, `llm_state`, `flow_state`, `billing_ledger_state`. Ни одного `process_step` с `overallStatus: "active"`.

---

## Кейс 1: Dashboard не показывает process steps во время выполнения

### Диагноз
Backend dashboard (`workflows/dashboard_workflow.py:82`) создаёт `process_flow` и вызывает `flow.step("snapshot")`, `flow.step("quick_stats")` и т.д. Каждый шаг вызывает `emit_process_step_event()`. Но completion gate (`request_emitter.py:327`) блокирует ВСЕ эти события, потому что `cs.start_request()` никогда не вызывается.

### Файлы
- `activities/process_flow.py` — контекстный менеджер `process_flow()` (нет `start_request`)
- `chat/handlers/request_emitter.py:314-333` — `emit_process_step_event()` с gate
- `runtime/session/models.py:75-84` — `CoinSession.start_request()` / `is_request_active()`
- `workflows/dashboard_workflow.py:82-171` — workflow с 8+ шагами

### Правка

**Вариант A (рекомендуемый): Зарегистрировать request в `process_flow`**

Файл: `activities/process_flow.py`, в контекстном менеджере `process_flow()` (~строка 202)

```python
@asynccontextmanager
async def process_flow(request_id, request_kind, asset_symbol, ...):
    flow = ProcessFlow.create(...)

    # FIX: Register request as active so completion gate passes
    if asset_symbol and request_id:
        from runtime.session.state import get_coin_session
        cs = get_coin_session(asset_symbol.upper())
        if cs.active_request_id is None or cs.completion_state == "done":
            cs.start_request(request_id)

    with request_source_tracker(request_id) as tracker:
        emitter = FlowEmitter(flow, source_tracker=tracker)
        ...
```

**Вариант B (минимальный): Убрать gate для active events в `emit_process_step_event`**

Файл: `chat/handlers/request_emitter.py:323-328`

```python
# БЫЛО:
if not cs.is_request_active(flow.request_id) and flow.status != "done":
    return

# СТАЛО: Auto-register request on first active event
if not cs.is_request_active(flow.request_id):
    if flow.status in ("done", "failed", "stopped"):
        pass  # terminal events always pass
    else:
        cs.start_request(flow.request_id)  # auto-register
```

**Рекомендация**: Вариант A — чище, одно место изменения, явная регистрация.

### Результат
- Фронт получит `process_step` события с `overallStatus: "active"` в реальном времени
- `ProcessFlowCard` покажет шаги: "Collecting market snapshot → Building quick stats → ..."
- `useProcessFlow` hook редуцирует их в `ProcessFlowState` с `activeStep` и `completedSteps`

---

## Кейс 2: Dashboard не сохраняет process steps после завершения

### Диагноз
После Кейса 1 (fix gate), backend будет отправлять все `process_step` events. Финальный `process_step(done)` уже приходит. Далее `emit_request_record()` отправляет `request_record` event. Frontend `useRequestRecords` hook собирает их.

Переключение в `ChatMessages.tsx:77`:
```tsx
{processFlow.overallStatus !== "active" && requestRecords.has(processFlow.requestId)
  ? <RequestRecordCard record={...} />
  : <ProcessFlowCard flow={processFlow} position="inline" />}
```

Уже сейчас: `processFlow` есть (status='done'), `requestRecords` должен тоже заполняться (event #10 в логах — request_record). Если `RequestRecordCard` не рендерится, то проблема в:
1. `useRequestRecords` не находит событие (фильтр по asset)
2. `requestRecords.has(processFlow.requestId)` → false

### Правка

1. **Добавить debug лог** для `requestRecords` (временно):

Файл: `frontend-vike/src/components/ChatView.tsx`, после строки с `requestRecords`:
```tsx
console.log("[DEBUG] requestRecords:", requestRecords.size,
  processFlow ? requestRecords.has(processFlow.requestId) : "no flow");
```

2. **Если requestRecords пуст** — проверить что `collectStateEvents` включает `request_record` events (event type фильтрация).

3. **Если requestRecords есть но не рендерится** — проверить `anchorMessageId` matching (ProcessFlowCard рендерится inline только если `processFlow.anchorMessageId === msg.id`).

### Ожидаемый результат после fix кейса 1
- `ProcessFlowCard` показывает шаги во время работы
- После completion переключается на `RequestRecordCard` с:
  - steps timeline
  - sources list
  - widgets count
  - duration
  - cost
  - summary

---

## Кейс 3: trade_ideas отдаёт stale/mock данные

### Диагноз
LLM provider = `DemoProvider` (placeholder API key в `.env`). Цепочка:

1. `.env`: `ANTHROPIC_API_KEY=sk-ant-...` (placeholder, `< 20 chars`)
2. `llm/factory.py:18`: `_is_placeholder_key()` → True
3. `llm/factory.py:106-132`: auto mode → Claude rejected → Qwen empty → **DemoProvider**
4. `llm/research.py:102`: `is_available = llm.name != "demo"` → **False**
5. `mcp_bus/orchestrator.py:86`: `has_llm_research` → **False**
6. `chat/services/trade_service.py:84-92`: `fetch_with_llm_fallback()` → mock fallback
7. `mock/scenarios.py:359-378`: **Hardcoded prices** `{"BTC": 68000, ...}`

### Файлы
- `mock/scenarios.py:359-378` — hardcoded prices в `idea_data()`
- `activities/llm_summary.py:38-81` — `fetch_with_llm_fallback()` с mock fallback
- `chat/services/trade_service.py:84-92` — вызов с mock lambda

### Правка

**A. Mock должен использовать live snapshot цены (не hardcoded)**

Файл: `mock/scenarios.py`, метод `idea_data()`:

```python
def idea_data(self) -> IdeaData:
    # Use live snapshot price if available, else hardcoded fallback
    from runtime.session.adapter import session
    snapshot = session.get("last_snapshot")
    if snapshot and snapshot.asset == self.asset and snapshot.technical:
        price = snapshot.technical.get("price", 0)
    else:
        price = 0

    if not price:
        # Ultimate fallback: hardcoded (only if no data at all)
        _fallback = {"BTC": 68000, "ETH": 3250, "SOL": 142, "BNB": 620, "ARB": 1.2}
        price = _fallback.get(self.asset, 100)

    return IdeaData(
        asset=self.asset,
        side="buy",
        timeframe="4h",
        entry_price=round(price * 0.995, 2),
        stop_loss=round(price * 0.96, 2),
        take_profit=round(price * 1.06, 2),
        ...
    )
```

**B. fetch_with_llm_fallback должен прокидывать live context в mock**

Файл: `activities/llm_summary.py`:

Передавать текущий snapshot в mock function, а не использовать hardcoded values.

**C. Summary text тоже должен использовать актуальные данные**

Текст типа "$95k support, ETF inflows, year-end rally" генерируется LLM или из mock template. Mock template должен быть neutral/generic, без конкретных цен.

---

## Кейс 4: whale_tracker теряет process steps после completion

### Диагноз
Та же корневая причина что и Кейс 1/2. `whale_tracker` (`chat/services/market_service.py:55-76`) использует `process_flow`, но completion gate блокирует active events.

Если пользователь видел шаги для whale_tracker — это могла быть legacy `RequestTraceCard` (через `process_state` events от `send_request_state`). Но для V2 `ProcessFlowCard` — те же проблемы.

### Правка
Fix Кейса 1 (зарегистрировать request в process_flow) автоматически исправит и whale_tracker:
- Активные шаги будут видны во время работы
- После completion → `RequestRecordCard` сохранится в чате

---

## Кейс 5: Убрать live и зелёную точку после completion

### Диагноз
CSS в `frontend-vike/src/styles/_process-ux-v2.scss:352-374`:
```scss
.rx-process-flow--done {
  .rx-process-flow__dot,
  .rx-process-flow__live-dot {
    animation: none !important;
  }
}
```

Это ДОЛЖНО работать. Но есть два сценария когда не работает:

1. **ProcessFlowCard в done state рендерится вместо RequestRecordCard** — потому что `requestRecords` ещё не получен. В этот момент рендерится `DoneFlowCard` с `.rx-process-flow--done` классом. CSS должен убрать анимации.

2. **RequestTraceCard (legacy)** — имеет свой `rx-request-trace__dot--active` и `.rx-trace-live` класс. Проверить что при completion эти классы убираются.

### Файлы
- `frontend-vike/src/components/ProcessFlowCard.tsx` — `DoneFlowCard` component
- `frontend-vike/src/styles/_process-ux-v2.scss:352-374` — done state styles
- `frontend-vike/src/styles/_request-trace.scss` — legacy trace styles

### Правка

**A. Проверить что DoneFlowCard не рендерит live dot**

Файл: `frontend-vike/src/components/ProcessFlowCard.tsx`

В `DoneFlowCard` не должно быть элемента с классом `rx-process-flow__live-dot`. Если есть — убрать.

**B. Усилить CSS override для done/completed**

Файл: `frontend-vike/src/styles/_process-ux-v2.scss`:
```scss
.rx-process-flow--done,
.rx-process-flow--failed,
.rx-process-flow--stopped {
  .rx-process-flow__live-dot {
    display: none !important;  // полностью скрыть, а не просто остановить анимацию
  }
  .rx-process-flow__dot {
    animation: none !important;
    box-shadow: none !important;
  }
}
```

**C. RequestRecordCard не должен показывать active indicators**

Проверить `RequestRecordCard.tsx` — статусная точка должна быть статичной (зелёная для done, красная для failed).

---

## Кейс 6: Desktop и mobile показывают разные данные

### Диагноз
Исследование показало: **одни и те же компоненты** на desktop и mobile. Единственная CSS разница — `@media (max-width: 480px)` для layout (flex-wrap). Нет conditional rendering по размеру экрана.

Если пользователь видит разницу, то это потому что:
1. **На mobile рендерится legacy `RequestTraceCard`**, а на desktop — V2 `ProcessFlowCard` (или наоборот)
2. **Разные состояния сессии** — mobile подключен к другому бэкенд-инстансу
3. **Кэш браузера** — mobile показывает старую версию фронта

### Правка
После fix Кейса 1 оба клиента будут получать одинаковые `process_step` events. Нужно убедиться:

1. `RequestRecordCard` показывает ВСЕ поля (sources, duration, cost, steps, widgets) и на desktop, и на mobile
2. Нет `display: none` для отдельных секций на desktop
3. Compact view показывает достаточно данных (сейчас: steps count, widgets count, duration, cost)

**Файл для проверки**: `frontend-vike/src/components/RequestRecordCard.tsx`
- Compact view: steps, widgets, duration, cost (показываются всегда)
- Expanded view: sources, step details, agents (показываются по клику)
- Оба view одинаковые на всех размерах экрана

---

## Кейс 7: Sources не должны жить внутри виджетов

### Диагноз
**Уже исправлено!** `CardMeta.to_html()` в `widgets/html/base.py` возвращает пустую строку:

```python
class CardMeta:
    """Source/confidence/freshness data is now shown exclusively in the
    process-history / RequestRecord block, NOT inside widget cards.
    ``to_html`` intentionally returns an empty string."""

    def to_html(self) -> str:
        return ""
```

НО виджеты могут всё ещё показывать source-like badges в header:
- Badge "Live" в header — это просто статусный индикатор, не source info
- "2 sources", "Conf: 85%" — если пользователь всё ещё видит это, значит:
  1. Старый кэш фронта
  2. Или inline HTML в widget body содержит hardcoded source badges

### Правка

**A. Проверить widget HTML renderers на hardcoded source badges**

Grep по файлам `widgets/html/`:
```bash
grep -r "sources\|Conf:\|confidence" widgets/html/
```

Если находятся hardcoded badges — удалить. Sources должны быть ТОЛЬКО в `RequestRecordCard`.

**B. Header badge "Live" — оставить** (это индикатор data freshness, не source)

---

## Кейс 8: Sources показываются неполно на web

### Диагноз
`RequestRecordCard` показывает sources в expanded view через `SourceLine` component:
- Provider name (кликабельный если есть URL)
- Source type badge (live/llm/demo)
- Freshness label
- Tokens used
- Latency

### Файлы
- `frontend-vike/src/components/RequestRecordCard.tsx` — `SourceLine` component
- `frontend-vike/src/types/record.ts` — `SourceRecordPayload` type

### Правка

**A. Compact view должен показывать краткую source info**

Сейчас compact view: `N steps · N widgets · Xms · X cr`

Добавить: `N sources` в compact view:

Файл: `frontend-vike/src/components/RequestRecordCard.tsx`:
```tsx
// В compact meta:
{record.sources?.length > 0 && (
  <span className="rx-record__meta-item">{record.sources.length} sources</span>
)}
```

**B. URL source links должны быть кликабельными**

Проверить `SourceLine`: если `src.url` есть, рендерить `<a href={src.url} target="_blank">`.
Уже реализовано в коде — убедиться что backend передаёт `url` field.

**C. Expandable по дефолту для sources** (UX improvement)

Можно сделать sources секцию открытой по умолчанию (а не скрытой за expand).

---

## Кейс 9: BNB whale tracker — эталонный формат

### Диагноз
Пользователь видит для BNB whale_tracker:
- title
- 2 steps
- 1 widget
- 777ms
- 2 cr
- Sources

Это `RequestRecordCard` в compact mode. Этот формат — цель для всех остальных сценариев.

### Правка — выровнять все сценарии к этому формату

После fix Кейса 1 (completion gate), ВСЕ handlers с `process_flow` будут эмитить events:
- `dashboard` → N steps + N widgets + duration + cost + sources
- `market_mood` → 2 steps + 1 widget + duration + cost + sources
- `analyze` → N steps + duration + cost + sources
- `whale_tracker` → 2 steps + 1 widget + duration + cost + sources ✓ (уже работает)

Дополнительно:
1. **Убрать live dot после completion** (Кейс 5)
2. **Sources полностью видны** (Кейс 8)
3. **Desktop = mobile** (Кейс 6)
4. **Process steps в чате всегда** — RequestRecordCard не исчезает после completion

---

## Порядок реализации

### Фаза 1: Корневой fix (разблокирует Кейсы 1, 2, 4, 9)

| # | Файл | Изменение |
|---|------|-----------|
| 1 | `activities/process_flow.py` | Добавить `cs.start_request(request_id)` в `process_flow()` context manager |
| 2 | Удалить debug console.logs | `frontend-vike/src/components/ChatView.tsx`, `frontend-vike/src/lib/hooks/useChatSession.ts` |

### Фаза 2: UX polish (Кейсы 5, 6, 8)

| # | Файл | Изменение |
|---|------|-----------|
| 3 | `frontend-vike/src/styles/_process-ux-v2.scss` | `display: none !important` для `.rx-process-flow__live-dot` в done state |
| 4 | `frontend-vike/src/components/ProcessFlowCard.tsx` | Убедиться DoneFlowCard не рендерит live dot |
| 5 | `frontend-vike/src/components/RequestRecordCard.tsx` | Добавить sources count в compact view |

### Фаза 3: Data freshness (Кейс 3)

| # | Файл | Изменение |
|---|------|-----------|
| 6 | `mock/scenarios.py` | `idea_data()` использует live snapshot price вместо hardcoded |

### Фаза 4: Cleanup (Кейс 7)

| # | Файл | Изменение |
|---|------|-----------|
| 7 | `widgets/html/*.py` | Grep и удалить любые hardcoded source/confidence badges из widget HTML |

---

## Тестирование

### Чеклист после каждой фазы

- [ ] Dashboard BTC: видны process steps ВО ВРЕМЯ выполнения (Фаза 1)
- [ ] Dashboard BTC: RequestRecordCard после completion с steps, sources, cost (Фаза 1)
- [ ] Whale tracker BTC: steps видны и сохраняются (Фаза 1)
- [ ] Market mood SOL: нет live dot после completion (Фаза 2)
- [ ] RequestRecordCard: sources кликабельные и раскрываемые (Фаза 2)
- [ ] Desktop = mobile по составу данных (Фаза 2)
- [ ] Trade ideas BTC: цены ≈ live price (Фаза 3)
- [ ] Виджеты: нет source badges внутри (Фаза 4)
