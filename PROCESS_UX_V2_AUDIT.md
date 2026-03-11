# Process UX V2 — Audit по свежим тестам (2026-03-11)

> **Источник:** мануальное тестирование (desktop + mobile, все entry points)
> **Статус:** 8 конкретных недоработок для финальных правок
> **Контекст:** process block стал заметно чище, steps/widgets/duration/cost появились,
> часть сценариев выглядит близко к нужному. Ниже — то, что **ещё не доработано**.

---

## Оглавление

1. [Убрать live / зеленую точку после завершения](#1-убрать-live--зеленую-точку-после-завершения)
2. [Process history должен сохраняться в чате](#2-process-history-должен-сохраняться-в-чате)
3. [Единый стандарт для всех сценариев](#3-единый-стандарт-для-всех-сценариев)
4. [Desktop и mobile расходятся по содержанию](#4-desktop-и-mobile-расходятся-по-содержанию)
5. [Sources неполно и не в том месте](#5-sources-неполно-и-не-в-том-месте)
6. [Whale Pressure = эталон, дотянуть остальные](#6-whale-pressure--эталон-дотянуть-остальные)
7. [Dashboard теряет history после завершения](#7-dashboard-теряет-history-после-завершения)
8. [Bottom line summary отсутствует](#8-bottom-line-summary-отсутствует)

---

## 1. Убрать live / зеленую точку после завершения

### Кейс

`Analyze market mood for SOL on 4H` — результат выдан, process завершен, но:
- остается зеленая пульсирующая точка (`.rx-process-flow__dot--active`)
- остается label "live"
- выглядит так, будто процесс ещё идет

### Корневая причина

**ProcessFlowCard.tsx** — `DoneFlowCard` рендерится с `overallStatus === "done"`,
но `useProcessFlow` может вернуть stale `active` state если:
1. Последний `process_step` event с `overallStatus: "done"` **не дошел** (dedup/race)
2. Frontend предпочитает active flow over done flow (useProcessFlow.ts:138-141):
   ```typescript
   const activeFlows = all.filter(f => f.overallStatus === "active" || f.overallStatus === "stopped");
   if (activeFlows.length > 0) return activeFlows[activeFlows.length - 1];
   ```
   Если active event пришел после done — flow показывается как active.
3. Legacy LiveIndicator (ChatView.tsx:703-704) рендерится **параллельно** V2
   flow card когда `!processFlow` с legacy trace — зеленая точка из `_request-trace.scss:210`

**CSS:** `_process-ux-v2.scss:374-377` — анимация `rx-process-pulse` на `.rx-process-flow__dot--active`
не имеет механизма остановки при переходе в done state.

### Файлы

| Файл | Строки | Проблема |
|------|--------|----------|
| `frontend-vike/src/hooks/useProcessFlow.ts` | 138-141 | Prefer active over done — stale active wins |
| `frontend-vike/src/components/ChatView.tsx` | 703-704 | Legacy LiveIndicator рендерится параллельно V2 |
| `frontend-vike/src/styles/_process-ux-v2.scss` | 374-377 | Анимация active dot не останавливается |
| `frontend-vike/src/styles/_request-trace.scss` | 201-210 | Legacy live indicator dot CSS |

### Что нужно сделать

1. **useProcessFlow:** после получения `done` event для requestId — отбрасывать
   любые stale `active` events для того же requestId. Done = финальный state.
2. **ChatView:** удалить legacy `LiveIndicator` рендер (строки 703-704) целиком —
   V2 ProcessFlowCard уже покрывает live state.
3. **ProcessFlowCard:** убедиться что `DoneFlowCard` **никогда** не рендерит
   active dot или пульсацию. Класс `.rx-process-flow--done` должен отключать
   все анимации:
   ```scss
   .rx-process-flow--done .rx-process-flow__dot,
   .rx-process-flow--done .rx-process-flow__step-mark,
   .rx-process-flow--done .rx-process-flow__step-label {
     animation: none !important;
     -webkit-text-fill-color: initial;
   }
   ```
4. **Правило:** live/active markers — **только** на `overallStatus === "active"`.
   После completion — only static completed state, no active markers.

---

## 2. Process history должен сохраняться в чате

### Кейс

Dashboard:
- в момент выполнения логи видны
- виджеты приходят
- после завершения в истории **не остается**: steps, sources, duration, cost, work history

### Корневая причина

Цепочка зависимостей ломает persistence:

1. **Backend:** `emit_request_record()` (state_emitters.py:527+) эмитит `request_record`
   event, но **только если** `FlowEmitter.finish()` вызвался корректно с source_tracker.
   Для dashboard workflow — pipeline может завершиться до `finish()`, или source_tracker
   пустой → record не формируется.

2. **Frontend:** `useRequestRecords.ts` собирает `request_record` events, но:
   - ChatView (строка 670-671) показывает `RequestRecordCard` **только когда**
     `processFlow.overallStatus !== "active" && requestRecords.has(processFlow.requestId)`.
   - Если `request_record` event не пришел — fallback на `ProcessFlowCard` → `DoneFlowCard`,
     который показывает только title + steps (без sources, cost, duration как отдельный блок).

3. **State cleanup:** `CoinSession.complete_request()` (state_emitters.py:514-515)
   может **удалить** intermediate events из `state_events` буфера. При hydration
   `collectStateEvents()` фильтрует `isHydrated && !isTerminal` (chat-helpers.ts:136-138)
   → live process events пропадают, и если `request_record` не был сохранен —
   history block полностью теряется.

### Файлы

| Файл | Строки | Проблема |
|------|--------|----------|
| `chat/handlers/state_emitters.py` | 527+ | `emit_request_record` не гарантированно вызывается |
| `activities/process_flow.py` | 185-189 | Auto-finish не всегда передает полный контекст |
| `frontend-vike/src/hooks/useRequestRecords.ts` | 20-53 | Зависит от `request_record` event |
| `frontend-vike/src/components/ChatView.tsx` | 670-671 | Fallback без record = минимальная карточка |
| `frontend-vike/src/lib/chat-helpers.ts` | 136-138 | Hydration фильтрует non-terminal events |

### Что нужно сделать

1. **Backend:** гарантировать эмиссию `request_record` event для **каждого** завершенного
   запроса. `FlowEmitter.__aexit__` (process_flow.py) должен **всегда** вызвать
   `emit_request_record()` при успешном завершении, даже если source_tracker пустой.

2. **Persistence:** `request_record` event должен сохраняться в `CoinSession.request_records`
   (уже есть в models.py) **и** переживать `complete_request()` cleanup. Record — это
   финальный артефакт, не intermediate event.

3. **Frontend fallback:** если `request_record` не пришел, `DoneFlowCard` должен показывать
   максимум доступной информации из `ProcessFlowState`:
   ```
   title · N steps · M widgets · Xms · Y cr
   ```
   А не просто title + "Complete".

4. **Минимальный набор в history:**
   - title
   - completed steps
   - widgets count
   - duration
   - cost
   - sources (если доступны)
   - short summary

---

## 3. Единый стандарт для всех сценариев

### Кейс

Поведение неравномерное:
- где-то лог остается, где-то исчезает
- где-то подробная разбивка, где-то ничего
- из quick actions часто process history **не остается**

### Корневая причина

**Разные entry points используют разные пути:**

| Entry Point | Handler path | Process flow? | Request record? |
|-------------|-------------|---------------|-----------------|
| Chat message | `command_router → handler → process_flow` | Да | Зависит от handler |
| Quick action (HotCommands) | `runHotCommand → handleSend` | Да | Зависит от handler |
| Dashboard button | `runHotCommand("dashboard")` | Да | Ненадежно (long pipeline) |
| Action callback | `handle_action → handler` | Иногда | Редко |
| Welcome screen suggestion | `handleSend` | Да | Зависит от handler |

Проблемы:
1. **Quick actions:** `runHotCommand` вызывает `handleSend` (ChatView.tsx) который
   идет через тот же socket path, но `pendingRequest` может не сброситься (commandsBusy
   уже не блокирует, но process flow может не начаться если handler не использует
   `process_flow` context manager).

2. **Action callbacks:** `app.py` action handler может обойти `process_flow` целиком,
   оставив только `task_start/task_end` events (не V2 process_step).

3. **Нет единого middleware:** каждый handler самостоятельно решает, использовать ли
   `async with process_flow(...)` или нет. Нет enforce на уровне router.

### Файлы

| Файл | Проблема |
|------|----------|
| `chat/command_router.py` | Не enforces `process_flow` usage |
| `chat/services/*.py` | Каждый handler решает сам |
| `app.py` | Action callbacks обходят process flow |
| `frontend-vike/src/components/ChatView.tsx` | Нет fallback для non-V2 handlers |

### Что нужно сделать

1. **Router-level enforcement:** `command_router.py` должен **оборачивать** каждый
   handler в `async with process_flow(...)` если handler сам не делает это.
   Либо: require все handlers использовать process_flow и lint это.

2. **Action callbacks:** `handle_action` в `app.py` должен тоже создавать `process_flow`
   для любого action который запускает реальную работу.

3. **Единый стандарт:** для ЛЮБОГО entry point:
   - Chat → process_flow → steps → record
   - Quick action → process_flow → steps → record
   - Dashboard → process_flow → steps → record
   - Action button → process_flow → steps → record

4. **Тест:** после правки запустить каждый entry point и убедиться что process
   history block остается в чате.

---

## 4. Desktop и mobile расходятся по содержанию

### Кейс

Mobile process block показывает:
- sources, cost, duration, live/real-time, step details

Desktop/web часть данных **не показывается** или показывается обрезанно.

### Корневая причина

**Backend одинаковый** — оба получают те же events через Socket.IO.

Проблема на **frontend:**
1. `RequestRecordCard.tsx` — `.rx-record__title` имеет `max-width: 180px` и
   `text-overflow: ellipsis` (scss строка 50-53). На desktop это режет длинные title.
2. `.rx-record__meta` (scss строка 56-68) показывает steps/widgets/duration/cost
   в одну строку. На узком desktop viewport meta-items могут скрываться за `overflow`.
3. Sources section в expanded view (`rx-record__sources`) не адаптирована — на desktop
   может быть скрыта если `hasDetails` false (RequestRecordCard.tsx:87).
4. **CSS responsive отсутствуют:** `_process-ux-v2.scss` не содержит ни одного
   `@media` query. Нет адаптации под desktop vs mobile.

### Файлы

| Файл | Строки | Проблема |
|------|--------|----------|
| `frontend-vike/src/styles/_process-ux-v2.scss` | 47-53 | `max-width: 180px` на title |
| `frontend-vike/src/styles/_process-ux-v2.scss` | 56-68 | Meta overflow не handled |
| `frontend-vike/src/styles/_process-ux-v2.scss` | — | Нет `@media` queries |
| `frontend-vike/src/components/RequestRecordCard.tsx` | 100-109 | Compact meta может быть обрезана |

### Что нужно сделать

1. **Данные одинаковые:** desktop и mobile **должны** показывать одинаковый набор:
   - steps
   - sources
   - widgets count
   - duration
   - cost
   - status
   - summary

2. **Отличия только в layout:**
   - Desktop: compact view в одну строку, expanded details в grid
   - Mobile: compact может быть stacked (multi-line), expanded details в list

3. **CSS fixes:**
   - Убрать `max-width: 180px` с title или сделать адаптивным
   - Добавить `flex-wrap: wrap` на `.rx-record__meta` для desktop fallback
   - Добавить `@media` breakpoints для responsive adaptation

4. **Audit:** проверить что `RequestRecordCard` и `ProcessFlowCard` одинаково
   отображают **полный** набор данных на desktop и mobile.

---

## 5. Sources неполно и не в том месте

### Кейс

На web:
- видно просто "Sources"
- ссылки неактивные
- данные не показываются нормально

В виджете:
- Live, Conf, source-like provenance
- Alternative.me / Binance

Source/provenance **размазан**: часть в виджете, часть в process block, часть теряется.

### Корневая причина

**Два отдельных source пути:**

1. **Widget-level sources:** `CardMeta` (models/widgets.py) содержит `data_source`,
   `confidence`, `updated_ago`. Рендерятся **внутри** каждого widget card.

2. **Process-level sources:** `SourceTracker` (chat/source_tracker.py) собирает
   provider calls per request. Передаются через `request_record` event поле `sources[]`.
   `RequestRecordCard.tsx` рендерит в expanded view секцию "Sources".

Проблемы:
- `SourceTracker` может не записать все calls — зависит от того, вызывает ли
  каждый MCP provider `record_call()`.
- `RequestRecordCard` Sources section показывает provider name + type + freshness,
  но **нет clickable links** к реальным source URLs.
- Widget-internal provenance (Alternative.me / Binance) **не дублируется** в
  process record sources — два слоя не связаны.
- Слово "Sources" в DoneFlowCard вообще не рендерится — это только в RequestRecordCard
  expanded view, который может не показаться (см. issue #2).

### Файлы

| Файл | Проблема |
|------|----------|
| `chat/source_tracker.py` | Не все providers записывают calls |
| `chat/request_record.py` | `SourceRecord` не содержит `url` field |
| `frontend-vike/src/components/RequestRecordCard.tsx` | Sources без clickable links |
| `models/widgets.py` | `CardMeta.data_source` отдельный от process sources |

### Что нужно сделать

1. **Sources в process history, не в виджете:**
   - Process history block = единственное место для sources/provenance
   - Виджет показывает только данные, без source metadata
   - Sources section в `RequestRecordCard` должна содержать:
     - sources used (provider names)
     - live / real-time / fallback / demo
     - confidence (если есть)
     - duration
     - cost

2. **Clickable или readable:**
   - Если source имеет URL — показывать как кликабельную ссылку
   - Если нет URL — показывать как readable list: `"Alternative.me — live — real-time"`
   - **Не** просто слово "Sources" без содержимого

3. **Backend:** `SourceRecord` (request_record.py) добавить опциональное поле `url: str | None`.
   MCP providers при `record_call()` передавать URL если известен.

4. **Frontend:** `SourceLine` в `RequestRecordCard.tsx` — рендерить `<a href>` если
   `source.url` существует, иначе plain text.

5. **Widget cleanup:** перенести `data_source`, `confidence`, `updated_ago` из widget
   header в process record. Виджет становится чище.

---

## 6. Whale Pressure = эталон, дотянуть остальные

### Кейс

`Analyze BNB on 4H with trend, whales, and risk context` — process block:
- Tracking Whale Pressure for BNB
- 2 steps
- 1 widget
- 777ms
- 2 cr
- Sources
- steps visible

Это **ближе всего** к правильному формату.

### Что работает в этом кейсе

1. Task header корректный (noun form)
2. Steps показываются
3. Widget count есть
4. Duration есть
5. Cost есть
6. Sources label есть

### Что ещё нужно дочистить в эталоне

1. **Live badge** — остается после completion (см. issue #1)
2. **Sources** — показывает label без содержимого (см. issue #5)
3. **Desktop/mobile** — meta может обрезаться (см. issue #4)
4. **History persistence** — record может не сохраниться (см. issue #2)

### Что нужно сделать

Взять формат Whale Pressure как **базовый эталон** и дотянуть до него:

| Сценарий | Текущий статус | Что дотянуть |
|----------|---------------|--------------|
| Market mood | Частично работает | Гарантировать record, убрать live badge |
| Dashboard | Process теряется после виджетов | Полный record + history persistence |
| Quick actions | Часто без history | Enforce process_flow |
| Стартовые запросы | Зависит от handler | Enforce process_flow |
| Analyze | Близко к эталону | Проверить sources, summary |
| Trade setup | Частично | Проверить full record |
| Daily alpha | Двойной flow | Унифицировать в один flow |

**Правило:** каждый сценарий должен в итоге показывать:
```
[dot] Title                    N steps · M widgets · Xms · Y cr
  ✓ Step 1
  ✓ Step 2
  Sources: provider1 (live), provider2 (cached)
  Summary: краткий итог
```

---

## 7. Dashboard теряет history после завершения

### Кейс

Dashboard:
- live-логи есть во время выполнения
- виджеты публикуются
- после завершения history блока **почти нет**
- процесс не остается как inspectable record

### Корневая причина

Dashboard = самый тяжелый pipeline:
- 6 виджетов
- Множество шагов
- Длительный execution time
- Progressive streaming

Проблемы специфичные для dashboard:

1. **`dashboard_workflow.py`:** виджеты стримятся progressively через `send_widget()`.
   Process flow шаги могут завершиться **до** последнего виджета. `FlowEmitter.finish()`
   вызывается в конце, но к этому моменту frontend уже мог `complete_request()`.

2. **Multiple widget events:** каждый `send_widget()` создает separate message.
   Между виджетами — process_step events. При hydration промежуточные events
   фильтруются (chat-helpers.ts:136-138), оставляя только terminal.

3. **`request_record` timing:** если `emit_request_record()` вызывается после
   `complete_request()`, event может не попасть в буфер `state_events`.

4. **Frontend priority:** ChatView (строка 670-671) — `requestRecords.has(processFlow.requestId)`
   может быть false если record event прилетел с задержкой или был отфильтрован.

### Файлы

| Файл | Проблема |
|------|----------|
| `workflows/dashboard_workflow.py` | Progressive streaming + flow завершение timing |
| `activities/process_flow.py` | finish() → record timing issue |
| `chat/handlers/state_emitters.py` | emit_request_record после complete_request |
| `frontend-vike/src/components/ChatView.tsx` | record check может быть false |

### Что нужно сделать

1. **Порядок operations:** `emit_request_record()` **должен** вызываться **до**
   `complete_request()`. Sequence:
   ```
   flow.finish() → emit_process_step(done) → emit_request_record() → complete_request()
   ```

2. **Dashboard-specific:** для dashboard обязательно сохранять:
   - completed steps (все 6+)
   - widgets built (типы и количество)
   - sources used (все providers)
   - duration (total + per-stage)
   - cost
   - short summary

3. **FlowEmitter.__aexit__:** изменить порядок — сначала record, потом cleanup:
   ```python
   async with process_flow(...) as emitter:
       ...
   # __aexit__:
   # 1. finish() if still active
   # 2. emit_request_record()  ← BEFORE complete_request
   # 3. complete_request()
   ```

4. **Frontend fallback:** если `request_record` не пришел для dashboard —
   синтезировать minimal record из `ProcessFlowState` (completedSteps, taskHeader, etc).

---

## 8. Bottom line summary отсутствует

### Кейс

После результата часто есть только:
- process stats
- widget
- всё

Нет интерпретации: что главное увидела система, какой общий вывод, что важно дальше.

### Корневая причина

1. **Backend:** `FlowEmitter.finish(summary)` получает `completionSummary` — но
   обычно это техническое: `"3 steps completed"` или `"Market mood ready"`.
   Нет **interpretive summary** — что система на самом деле нашла.

2. **`RequestRecord.final_outcome`:** поле существует в модели (request_record.py),
   но **не заполняется** реальным содержательным итогом. Обычно пустая строка.

3. **Frontend:** `RequestRecordCard` показывает `record.completionSummary` и
   `record.finalOutcome` — но оба пустые или технические.

4. **Нет LLM-generated summary:** раньше был `mcp.generate_process_update()` для
   compact status, но его убрали (было медленное и ненадежное). Замена не сделана.

### Файлы

| Файл | Проблема |
|------|----------|
| `activities/process_flow.py` | `finish(summary)` = техническая строка |
| `chat/request_record.py` | `final_outcome` не заполняется |
| `frontend-vike/src/components/RequestRecordCard.tsx` | Нет рендера summary |

### Что нужно сделать

1. **Bottom line summary:** после heavy flows (dashboard, analyze, daily alpha)
   должен быть короткий итог:
   - что главное увидела система
   - какой общий вывод
   - что важно дальше

2. **Формат:** 1-3 коротких предложения. Не техническое завершение,
   а **интерпретация результата**.

3. **Реализация вариант A (deterministic):**
   Каждый handler формирует `final_outcome` из реальных данных:
   ```python
   # В dashboard handler:
   outcome = f"BTC {mood} with {whale_direction} whale pressure. "
   outcome += f"Key level: {support}/{resistance}. "
   outcome += f"Risk: {risk_level}."
   await emitter.finish(summary="Dashboard ready", outcome=outcome)
   ```

4. **Реализация вариант B (LLM post-process):**
   После finish — один быстрый LLM call для summary (не blocking):
   ```python
   # Non-blocking, fire-and-forget with timeout
   summary = await generate_bottom_line(widgets_data, timeout=2.0)
   record.final_outcome = summary
   ```

5. **Frontend:** `RequestRecordCard` или `DoneFlowCard` — показывать
   `finalOutcome` как последний блок:
   ```tsx
   {record.finalOutcome && (
     <div className="rx-record__summary">{record.finalOutcome}</div>
   )}
   ```

---

## Сводная матрица

| # | Issue | Severity | Effort | Зависит от |
|---|-------|----------|--------|-----------|
| 1 | Live dot после completion | P0 | S | — |
| 2 | History не сохраняется | P0 | M | — |
| 3 | Единый стандарт для entry points | P0 | L | #2 |
| 4 | Desktop/mobile расхождение | P1 | S | #2 |
| 5 | Sources неполные / не в том месте | P1 | M | #2 |
| 6 | Дотянуть все сценарии до эталона | P1 | L | #1, #2, #3 |
| 7 | Dashboard history теряется | P0 | M | #2 |
| 8 | Bottom line summary | P2 | M | #2 |

**S** = small (< 1h), **M** = medium (1-3h), **L** = large (3-6h)

---

## Рекомендованный порядок

```
Phase 1 (P0 fixes):
  #1 — убрать live/active markers после done     ← быстрый CSS + hook fix
  #2 — гарантировать request_record emission      ← backend sequencing fix
  #7 — dashboard record persistence               ← часть #2, но с доп. timing fix
  #3 — enforce process_flow для всех entry points  ← router/handler audit

Phase 2 (P1 polish):
  #4 — desktop/mobile data parity                 ← CSS responsive + title fix
  #5 — sources consolidation                      ← backend SourceRecord + frontend render
  #6 — все сценарии до эталона Whale Pressure     ← integration pass

Phase 3 (P2 enhancement):
  #8 — bottom line summary                        ← handler-level outcome generation
```

---

## Файлы, затрагиваемые правками

### Phase 1 (P0)

| Файл | Issues | Изменения |
|------|--------|-----------|
| `frontend-vike/src/hooks/useProcessFlow.ts` | #1 | Done event отбрасывает stale active |
| `frontend-vike/src/components/ChatView.tsx` | #1 | Удалить legacy LiveIndicator рендер |
| `frontend-vike/src/styles/_process-ux-v2.scss` | #1 | `.rx-process-flow--done` отключает анимации |
| `activities/process_flow.py` | #2, #7 | Гарантировать record emission, fix timing |
| `chat/handlers/state_emitters.py` | #2, #7 | emit_request_record перед complete_request |
| `frontend-vike/src/components/ProcessFlowCard.tsx` | #2 | DoneFlowCard fallback с полными данными |
| `chat/command_router.py` | #3 | Enforce process_flow wrapper |
| `app.py` | #3 | Action callbacks через process_flow |

### Phase 2 (P1)

| Файл | Issues | Изменения |
|------|--------|-----------|
| `frontend-vike/src/styles/_process-ux-v2.scss` | #4 | Responsive CSS, убрать max-width |
| `frontend-vike/src/components/RequestRecordCard.tsx` | #4, #5 | Responsive meta, clickable sources |
| `chat/request_record.py` | #5 | SourceRecord += `url` field |
| `chat/source_tracker.py` | #5 | record_call += url parameter |
| Все `chat/services/*.py` | #6 | Каждый handler через process_flow + record |
| Все `workflows/*.py` | #6 | Проверить process_flow coverage |

### Phase 3 (P2)

| Файл | Issues | Изменения |
|------|--------|-----------|
| `chat/request_record.py` | #8 | `final_outcome` заполняется |
| `activities/process_flow.py` | #8 | FlowEmitter.finish() += outcome parameter |
| `chat/services/*.py` handlers | #8 | Каждый heavy handler формирует outcome |
| `frontend-vike/src/components/RequestRecordCard.tsx` | #8 | Рендер summary block |

---

## Тест-матрица после правок

| Сценарий | Проверить |
|----------|-----------|
| `market mood for SOL on 4H` | #1: нет live dot после done, #2: history сохранён |
| `analyze BNB on 4H with whales` | #6: эталонный формат, #5: sources полные |
| Dashboard для BTC | #7: record сохранён, #2: history полный, #8: summary есть |
| Quick action "Market Mood" | #3: history сохранён, #1: нет live после done |
| Quick action "Dashboard" | #3 + #7: record + history |
| Action button после виджета | #3: process_flow создан, record сохранён |
| Desktop vs Mobile | #4: одинаковые данные, разная верстка |
| `today's alpha for BTC` | #6: единый flow (не двойной), #8: summary |
| `plan for ETH on 4H` | #6: clean process flow, record |
| Стартовый запрос из пустого чата | #3: process_flow + record |
| Повторный запрос после первого | #2: оба records в истории |

---

# POST-IMPLEMENTATION AUDIT — Технический долг и улучшения

> **Дата:** 2026-03-11
> **Контекст:** Все 3 фазы из оригинального аудита реализованы. Ниже — новый аудит:
> оставшийся технический долг, неэффективности и предложения по улучшению.

---

## A. `state_emitters.py` — 1033 строки, нужен split

### Проблема

`chat/handlers/state_emitters.py` вырос до **1033 строк** с **24+ функциями**
из 7 разных групп ответственности. Файл стал god-module — сложно навигировать,
тестировать и поддерживать.

### Текущие группы ответственности

| Группа | Функции | Строки (≈) |
|--------|---------|------------|
| Widget emission | `emit_widget()`, `send_widget()`, `send_widget_grid()` + helpers | ~250 |
| Request state (legacy) | `send_request_state()`, `send_process_state()` | ~90 |
| Process step (V2) | `emit_process_step_event()` | ~50 |
| Request record | `emit_request_record()`, `build_request_record()` | ~120 |
| Request lifecycle | `complete_request_lifecycle()` | ~30 |
| Profile/session state | `emit_profile_state()`, `emit_session_state()`, helpers | ~200 |
| Flow/UI helpers | `send_message()`, `send_action_card()`, misc | ~300 |

### Предложение: split на 5 модулей

```
chat/handlers/
  state_emitters/
    __init__.py           # Re-exports для backward compat
    widget_emitters.py    # Widget emission (~250 строк)
    process_emitters.py   # V2 process_step + request_record (~200 строк)
    request_state.py      # Legacy send_request_state (~90 строк, → deprecate)
    profile_emitters.py   # Profile/session state (~200 строк)
    ui_helpers.py         # send_message, send_action_card, misc (~300 строк)
```

**Backward compat:** `__init__.py` реэкспортирует все публичные функции →
существующие `from chat.handlers.state_emitters import X` продолжают работать.

**Приоритет:** P1 — рефакторинг, не блокирует функциональность.

---

## B. Legacy `send_request_state()` — 23+ мертвых вызова

### Проблема

После перехода на V2 `process_flow` / `FlowEmitter`, старый путь
`send_request_state()` → `send_process_state()` **дублирует** V2 events
или стреляет в пустоту (frontend уже не слушает legacy events для
покрытых сценариев).

### Остаточные вызовы (23 штуки)

| Файл | Количество вызовов |
|------|--------------------|
| `chat/command_dispatchers.py` | 9 |
| `chat/command_router.py` | 8 |
| `chat/actions/setup_actions.py` | 10 |
| `chat/actions/position_actions.py` | 6 |
| `chat/actions/navigation.py` | 3 |
| `activities/widget_assembly.py` | 1 |

### Предложение

1. **Удалить** все `send_request_state()` вызовы из файлов, чьи handlers
   уже покрыты `process_flow` (command_router, command_dispatchers).
2. **Мигрировать** оставшиеся (setup_actions, position_actions, navigation)
   на `process_flow` или lightweight `FlowEmitter` usage.
3. **Deprecate** функцию `send_request_state()` в state_emitters.py.
4. После полной миграции — удалить функцию и legacy `process_state` event.

**Приоритет:** P1 — dead code, потенциал двойной эмиссии.

---

## C. `flow.finish()` без `outcome=` — 18 handlers

### Проблема

Phase 3 добавила deterministic outcome builders, но **18 handlers**
всё ещё вызывают `flow.finish()` без `outcome=` параметра → пользователь
не видит bottom-line summary для этих сценариев.

### Handlers без outcome

| Файл | Handler | Предложенный outcome |
|------|---------|---------------------|
| `portfolio_service.py` | `handle_portfolio_analysis` | Portfolio value + top position + P&L |
| `portfolio_service.py` | `handle_risk_overview` | Risk level + exposure summary |
| `market_service.py` | `handle_narrative` | Headline from narrative pulse |
| `trade_service.py` | `handle_trade_ideas` | # ideas + top pick direction |
| `trade_service.py` | `handle_pre_trade` | Pre-trade checklist verdict |
| `trade_service.py` | `handle_confirm_execute` | Order placed / rejected |
| `summary_service.py` | `handle_status` | Portfolio brief |
| `summary_service.py` | `handle_global_feed` | # feed items + key event |
| `summary_service.py` | `handle_model_info` | Model name + version |
| `summary_service.py` | `handle_natural_language` (2x) | Follow-up summary |
| `summary_service.py` | `handle_profiling` | Profile type |
| `orders_service.py` | `handle_orders_status` | # orders + net exposure |
| `orders_service.py` | `handle_decision_trace` | Decision verdict |
| `orders_service.py` | `handle_level_monitoring` | # levels tracked |
| `rebalance_workflow.py` | rebalance handler | Rebalance result |

### Предложение

Добавить deterministic outcome builders в `chat/outcome_builder.py`:
- `build_portfolio_outcome()`
- `build_orders_outcome()`
- `build_trade_ideas_outcome()`
- `build_feed_outcome()`
- `build_narrative_outcome()`
- `build_rebalance_outcome()`

**Приоритет:** P2 — UX polish, не critical.

---

## D. Frontend dead code — 2 артефакта

### Проблема

После Phase 1 (удаление LiveIndicator render из ChatView) остались orphaned
артефакты:

| Файл | Артефакт | Статус |
|------|----------|--------|
| `hooks/useRequestTraces.ts:186` | `showBottomLiveIndicator` | Computed, exported, **не используется** |
| `components/RequestTraceCard.tsx:128-148` | `LiveIndicator` component | Exported, **не импортируется нигде** |

### Предложение

1. Удалить `showBottomLiveIndicator` из `useRequestTraces.ts` return value
2. Удалить `LiveIndicator` component из `RequestTraceCard.tsx`
3. Clean up related interfaces

**Приоритет:** P2 — dead code cleanup.

---

## E. Missing `process_flow` coverage — 5 action handlers

### Проблема

Несколько action callbacks в `app.py` выполняют тяжёлую работу но
**не включены** в `_FLOW_ACTIONS` → нет process history для этих действий.

### Missing actions

| Action | Файл | Что делает |
|--------|------|-----------|
| `move_stop_breakeven` | `position_actions.py` | Modify stop loss |
| `partial_close` | `position_actions.py` | Partial position close |
| `cancel_position` | `position_actions.py` | Cancel orders |
| `cancel_plan` | `setup_actions.py` | Cancel trading setup |
| `close_setup` | `setup_actions.py` | Close setup wizard |

### Предложение

Добавить эти actions в `_FLOW_ACTIONS` set в `app.py`:
```python
_FLOW_ACTIONS = {
    # ... existing ...
    "move_stop_breakeven", "partial_close", "cancel_position",
    "cancel_plan", "close_setup",
}
```

**Приоритет:** P1 — пользователь не видит process trail для этих actions.

---

## F. `analysis_service.py` / `dashboard_service.py` — handler_span без process_flow

### Проблема

5 handlers используют только `handler_span` (трacing) вместо `process_flow`:
- `handle_analyze()`, `handle_asset_snapshot()`, `handle_quick_research()`,
  `handle_compare()` — все в `analysis_service.py`
- `handle_dashboard()` — в `dashboard_service.py`

Эти handlers **делегируют** в workflows (analysis_workflow, dashboard_workflow),
которые создают свой `process_flow`. Это корректно — handler_span для tracing,
process_flow внутри workflow.

### Статус: OK — не требует действий

Handlers-делегаторы правильно не создают `process_flow` — это делает workflow.
Двойной `process_flow` был бы ошибкой.

---

## G. Архитектурные улучшения

### G1. Типизация outcome builders

Текущие outcome builders принимают `Any` типы. Предложение:
```python
# Вместо:
def build_dashboard_outcome(symbol: str, widget_payloads: dict[str, Any]) -> str:

# Типизировать:
def build_dashboard_outcome(symbol: str, widget_payloads: dict[str, WidgetPayload]) -> str:
```

### G2. Request record persistence

`RequestRecord` эмитится через Socket.IO но **не персистится на бэкенде**
(только frontend `useRequestRecords` хранит в memory). При page reload —
records теряются.

**Предложение:** сохранять records в `CoinSession.request_records` (поле уже
существует в models) и восстанавливать при hydration.

### G3. Cost tracking accuracy

`CostBreakdown` заполняется частично — `llm_cost`, `data_cost`, `agent_cost`
часто нулевые. Нужно интегрировать реальные cost signals из billing system
в `build_request_record()`.

---

## Сводная матрица улучшений

| # | Улучшение | Приоритет | Effort | Блокируется |
|---|-----------|-----------|--------|-------------|
| A | Split state_emitters.py на 5 модулей | P1 | L | — |
| B | Удалить 23+ legacy send_request_state | P1 | M | — |
| C | Добавить outcome= в 18 handlers | P2 | M | — |
| D | Удалить frontend dead code (2 items) | P2 | S | — |
| E | Добавить 5 actions в _FLOW_ACTIONS | P1 | S | — |
| F | analysis/dashboard handler_span | OK | — | — |
| G1 | Типизация outcome builders | P3 | S | — |
| G2 | Request record backend persistence | P1 | M | — |
| G3 | Cost tracking accuracy | P2 | M | — |

**S** = small (< 1h), **M** = medium (1-3h), **L** = large (3-6h)

---

## Рекомендованный порядок реализации

```
Phase 4 (P1 — cleanup):
  E — добавить 5 missing actions в _FLOW_ACTIONS        ← 15 min fix
  B — удалить legacy send_request_state вызовы           ← systematic cleanup
  D — удалить frontend dead code                         ← 10 min fix
  A — split state_emitters.py                            ← большой рефакторинг

Phase 5 (P2 — polish):
  C — outcome= для оставшихся 18 handlers                ← outcome builders
  G3 — cost tracking accuracy                            ← billing integration

Phase 6 (P1 — architecture):
  G2 — request record backend persistence                ← hydration support
  G1 — типизация outcome builders                        ← type safety
```
