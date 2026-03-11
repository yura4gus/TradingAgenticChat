# UX Polish Audit — Post-Phase 6

Аудит 8 проблем UX, обнаруженных после завершения Process UX V2 (Phases 1-6).

---

## 1. Dashboard flow has no logs

### Статус: **FALSE — dashboard уже полностью покрыт**

**Текущая реализация:**
- `workflows/dashboard_workflow.py` — использует `process_flow()` с 8 шагами:
  `snapshot → quick_stats → market_mood → flow_pressure → levels → indicators → whale_tracker → summary`
- Каждый шаг эмитит `process_step` event через `FlowEmitter`
- `flow.finish()` автоматически вызывает `_emit_request_record()` + `_complete_lifecycle()`
- `finalize_pipeline_run()` вызывается до `flow.finish()` для persist pipeline metrics
- Outcome builder: `build_dashboard_outcome()` уже подключен
- LLM summary: `generate_summary_if_available()` вызывается, summary передаётся в `DashboardResult.summary_text`

**Файлы:**
- `workflows/dashboard_workflow.py:47-171` — 8-step flow
- `chat/services/dashboard_service.py:18-40` — handler wrapper
- `chat/outcome_builder.py:52-92` — outcome builder

**Вывод:** Проблема не подтверждена. Dashboard использует ту же инфраструктуру process_flow, что и все остальные workflows. Если пользователь не видит логи — проблема на стороне frontend rendering (см. пункт 4/6).

---

## 2. No AI summary after result

### Статус: **PARTIAL — покрытие неравномерное**

**Handlers С summary (14):**

| Handler | Файл | Метод отправки |
|---------|-------|---------------|
| `handle_portfolio_analysis` | portfolio_service.py | `batch.add_note()` |
| `handle_risk_warning` | portfolio_service.py | `generate_and_send_summary()` |
| `handle_trade_ideas` | trade_service.py | `batch.add_note()` |
| `handle_orders_status` | orders_service.py | `generate_and_send_summary()` |
| `handle_decision_trace` | orders_service.py | `generate_and_send_summary()` |
| `handle_sentiment` | market_service.py | `mcp.generate_summary()` |
| `handle_whale_tracker` | market_service.py | `mcp.generate_summary()` |
| `handle_token_safety` | market_service.py | `mcp.generate_summary()` |
| `handle_narrative` | market_service.py | `mcp.generate_summary()` |
| `handle_btc_analysis` | market_service.py | `mcp.generate_summary()` |
| `run_quick_research` | analysis_workflow.py | `generate_and_send_summary()` |
| `run_dashboard` | dashboard_workflow.py | `generate_summary_if_available()` |
| `run_compare` | compare_workflow.py | `generate_and_send_summary()` |
| `run_rebalance` | rebalance_workflow.py | `generate_summary_if_available()` |

**Handlers БЕЗ summary (7 реальных):**

| Handler | Файл | Причина |
|---------|-------|---------|
| `handle_trade_plan` | trade_service.py | workflow не генерирует summary |
| `handle_daily_alpha` | trade_service.py | mood есть, plan — нет |
| `handle_pre_trade` | trade_service.py | 3 виджета, нет summary |
| `handle_level_monitoring` | orders_service.py | нет summary |
| `handle_status` | summary_service.py | позиции без summary |
| `handle_global_feed` | summary_service.py | feed без summary |
| `run_analyze` | analysis_workflow.py | snapshot без summary |

**Предложение:**

Добавить `generate_and_send_summary()` к оставшимся 7 handlers:
- `trade_plan_workflow.py` → summary после setup card
- `handle_pre_trade` → summary после confirm
- `handle_level_monitoring` → summary после levels card
- `handle_status` → summary после positions
- `handle_global_feed` → summary после feed items
- `run_analyze` (analysis_workflow.py) → summary после snapshot
- `handle_daily_alpha` → summary уже частично есть (mood), добавить для plan

---

## 3. Widget sources are still inside widgets

### Статус: **TRUE — 12 виджетов содержат source/confidence footer**

**Архитектура footer:**
- `widgets/html/base.py:59-77` — класс `CardMeta` рендерит:
  - `<span class="rx-meta__sources">N sources</span>`
  - `<span class="rx-meta__confidence">Conf: N%</span>`
  - `<span class="rx-meta__updated">updated ago</span>`
- `widgets/html/base.py:138` — footer встраивается в `<div class="rx-widget__footer">`

**12 виджетов с CardMeta footer:**

| Виджет | Файл | Данные в footer |
|--------|-------|----------------|
| MarketMood | market_mood.py:88-92 | sources, confidence, updated_ago |
| BtcAnalysis | btc_analysis.py:73-76 | confidence, updated_ago |
| DexAlert | dex_alert.py:65-69 | sources, confidence, updated_ago |
| WhaleTracker | whale_tracker.py:81-82 | confidence, updated_ago |
| Indicators | indicators.py:108-109 | confidence, updated_ago |
| Levels | levels.py:83 | confidence, updated_ago |
| FlowPressure | flow_pressure.py:79 | confidence, updated_ago |
| PortfolioAnalysis | portfolio_analysis.py:75 | confidence, updated_ago |
| QuickStats | quick_stats.py:48 | confidence, updated_ago |
| NarrativePulse | narrative_pulse.py:82 | confidence, updated_ago |
| TokenOnchain | token_onchain.py:88 | confidence, updated_ago |
| Snapshot | snapshot.py:101 | updated_ago="just now" |

**Дополнительно в header (не footer):**
- `idea_card.py:42` — `subtitle=f"Conf: {data.confidence}%"`
- `decision_trace.py:45` — `badge=f"Conf: {data.confidence}%"`

**Предложение:**

Убрать `CardMeta` footer из всех 12 виджетов. Source/confidence/freshness данные уже есть в `RequestRecord.sources[]` и отображаются в process history block. Конкретно:

1. Изменить `CardMeta.to_html()` — return пустую строку (или удалить)
2. Оставить `data_source` attribute на `WidgetCard` (для CSS/theming)
3. Убрать `confidence` из subtitle/badge в idea_card и decision_trace
4. Переместить confidence в outcome_builder строку вместо виджета

---

## 4. Widgets overlap logs

### Статус: **FALSE — layout корректный**

**Текущая архитектура:**
- `ChatView.tsx:662-702` — sequential rendering:
  1. `MessageBubble` (widget inside)
  2. `ProcessFlowCard` (anchored to last user message)
  3. Action buttons
- Все элементы в normal document flow (no `position: absolute`)
- Flex column layout с `gap: 8px`
- `z-index` иерархия:
  - `z-index: 100` — setup panel overlay (modal)
  - `z-index: 10` — input presets popover
  - `z-index: 2` — trace anchor container
  - `z-index: 1` — messages area
  - default — process flow cards, message bubbles

**Вывод:** Overlap не подтверждён в коде. Если визуально наблюдается — вероятно связано с:
- Process flow card отображается ДО завершения (active state) и виджеты приходят позже
- Или hydration replay отправляет events в неправильном порядке

**Рекомендация:** Добавить `scroll-margin-bottom` на process flow card чтобы auto-scroll не обрезал его. Проверить hydration replay order (widgets → state events → records).

---

## 5. Live marker stays after completion

### Статус: **PROBABLE — race condition в completion sequence**

**Текущий flow:**
```
FlowEmitter.finish()
  ├─ ProcessFlow.finish() → status = "done"
  ├─ _emit() → emit process_step(done)         ← шаг A
  ├─ _emit_request_record()                     ← шаг B
  └─ _complete_lifecycle()                      ← шаг C
       └─ CoinSession.complete_request()
            └─ active_request_id = None
            └─ compact_state_events()
```

**Frontend protection (useProcessFlow.ts:41-69):**
- Pre-scan собирает все `requestId` с terminal status
- Фильтрует stale active events для этих requestId
- **НО:** если "done" event не доходит или приходит не в порядке — fallback возвращает последний active flow

**Корневые причины:**
1. Между шагами A, B, C могут эмититься stale events от concurrent кода
2. `completion gate` (state_emitters.py:496-502) блокирует **будущие** stale events, но не уже отправленные
3. Frontend fallback `activeFlows[length-1]` предпочитает active даже когда done существует

**Предложение:**

1. **Backend:** В `emit_process_step_event()` добавить `isTerminal: true` в payload при status="done"
2. **Backend:** В `_complete_lifecycle()` эмитить финальный `completion_marker` event
3. **Frontend:** В `useProcessFlow.ts` — если получен event с `isTerminal: true`, немедленно отбрасывать все active flows для этого requestId
4. **Frontend:** Таймаут — если active flow не получил done за 60s, показать "timed out" вместо live

---

## 6. Missing full post-run structure

### Статус: **PARTIAL — structure exists but inconsistent**

**Ожидаемый порядок после завершения:**
1. Result widgets (карточки с данными)
2. Process history block (steps / sources / duration / cost)
3. AI summary (bottom-line explanation)

**Текущее состояние:**
- **Widgets** — отправляются через `send_widget()` / `WidgetBatch` ✓
- **Process history** — `RequestRecord` эмитится через `emit_request_record()` ✓
- **AI summary** — покрытие неравномерное (см. п.2)
- **Outcome** — `final_outcome` поле в RequestRecord ✓ (Phase 5)

**Проблемы:**
1. Summary отправляется через `bus.send_message()` — это обычное сообщение, не привязано к RequestRecord
2. Нет гарантии порядка: summary может прийти до/после process history
3. На hydration replay — summary воспроизводится как отдельное сообщение

**Предложение:**

Не менять архитектуру (summary как отдельное сообщение работает), но:
1. Всегда отправлять summary **после** `flow.finish()` чтобы он шёл после process history
2. Добавить `requestId` к summary сообщению для привязки к request
3. Если `final_outcome` уже заполнен — использовать его как fallback когда LLM недоступен

---

## 7. Refactor hot actions above the input

### Статус: **TRUE — требуется аудит и обновление**

**Текущие hot actions (`chat/actions/navigation.py:118-266`):**

| # | Command | Label (implied) | Status |
|---|---------|-----------------|--------|
| 1 | dashboard | Build dashboard | ✓ OK |
| 2 | market mood | Market Mood | ✓ OK |
| 3 | feed | Global Feed | ✓ OK |
| 4 | today's alpha | Today's Alpha | ✓ OK |
| 5 | ideas | Trade Ideas | ✓ OK |
| 6 | plan | Trade Plan | ✓ OK |
| 7 | analyze | Analyze | ✓ OK — дублирует snapshot? |
| 8 | snapshot | Snapshot | ⚠️ Непонятно чем отличается от analyze |
| 9 | compare | Compare | ✓ OK |
| 10 | is token safe | Token Safety | ✓ OK |
| 11 | show whales | Whales | ✓ OK |
| 12 | risk | Risk | ✓ OK |
| 13 | audit | Audit | ✓ OK |
| 14 | orders | Orders | ✓ OK |
| 15 | status | Status | ✓ OK |
| 16 | model | Model Info | ⚠️ Не нужен пользователю |
| 17 | reset profile | Reset Profile | ⚠️ Редко используется |

**Проблемы:**
- `analyze` vs `snapshot` — неясное различие для пользователя
- `model` — техническая команда, не user-facing
- `reset profile` — редко используется, занимает место
- 17 hot actions — слишком много, нужна приоритизация

**Предложение:**

Разделить на 2 уровня:
- **Primary (8):** dashboard, market mood, plan, analyze, whales, risk, orders, ideas
- **Secondary (в "More..." dropdown):** feed, compare, token safety, audit, status, today's alpha, snapshot
- **Убрать:** model, reset profile (доступны через help/commands)

---

## 8. Refactor all command surfaces and widget/action labels

### Статус: **TRUE — рассинхронизация между surfaces**

**Command surfaces в системе:**

| Surface | Файл | Entries | Тип |
|---------|-------|---------|-----|
| Hot commands | navigation.py | 17 | Action buttons |
| Template registry | registry.py | 25 | NL triggers |
| Command catalog | help.py | 16 | Help table |
| Quick actions | quick_actions.py | 7 | Welcome buttons |
| Widget actions | actions.py | 5 types | Card buttons |
| Welcome suggestions | WelcomeScreen.tsx | 5 | Starter chips |
| Explicit routes | command_router.py | 20 | Intent→handler |
| Onboarding screens | flow.py | 5 | Profile setup |
| Position actions | position_actions.py | 4 | Position mgmt |
| Setup actions | setup_actions.py | 5 | Trade plan mgmt |
| Trace/risk actions | trace_actions.py | 3 | Info display |

**Выявленные несоответствия:**

1. **Naming:** "analyze" vs "snapshot" vs "btc_analysis" — три разных команды для похожего действия
2. **Template triggers** содержат legacy формулировки: "what's happening with $BTC" → неясно что запустится
3. **Command catalog** (`help.py`) может не совпадать с реальными hot commands
4. **Welcome suggestions** (`WelcomeScreen.tsx`) hardcoded и не обновляются при изменении commands
5. **Quick actions** (`quick_actions.py`) — 7 штук, но не все совпадают с hot commands
6. **Widget action labels** — "Generate Setup" vs "Get Setup" vs "View Full Setup" — inconsistent naming

**Предложение:**

### A. Единый словарь команд

Создать `chat/command_vocabulary.py` — single source of truth для всех labels:

```python
COMMANDS = {
    "dashboard": CommandMeta(
        label="Dashboard",
        hot_label="Dashboard",
        description="Auto-widget overview for current asset",
        cost="free",
    ),
    "analyze": CommandMeta(
        label="Analyze",
        hot_label="Analyze",
        description="Technical analysis with key levels",
        cost="5 credits",
    ),
    # ...
}
```

### B. Унификация naming

| Текущее | Новое | Причина |
|---------|-------|---------|
| analyze / snapshot / btc_analysis | analyze | одна команда |
| market mood / sentiment | market mood | user-facing term |
| show whales / whale_tracker | whales | короче |
| today's alpha / daily_alpha | daily alpha | consistent |
| is token safe / token_safety | token check | короче |

### C. Обновить все surfaces

1. `help.py` — обновить COMMAND_CATALOG из vocabulary
2. `navigation.py` — обновить hot commands labels
3. `WelcomeScreen.tsx` — обновить suggestions из vocabulary
4. `quick_actions.py` — синхронизировать с hot commands
5. `registry.py` — обновить trigger phrases
6. Widget action buttons — унифицировать labels

---

## Сводная таблица

| # | Issue | Status | Priority | Size | Phase |
|---|-------|--------|----------|------|-------|
| 1 | Dashboard flow no logs | FALSE | — | — | — |
| 2 | No AI summary | PARTIAL | P1 | M | 1 |
| 3 | Widget source footers | TRUE | P1 | M | 1 |
| 4 | Widgets overlap logs | FALSE | — | — | — |
| 5 | Live marker stays | PROBABLE | P1 | M | 2 |
| 6 | Missing post-run structure | PARTIAL | P2 | S | 2 |
| 7 | Hot actions refactor | TRUE | P2 | M | 3 |
| 8 | Command surfaces refactor | TRUE | P2 | L | 3 |

**S** = small (< 1h), **M** = medium (1-3h), **L** = large (3-6h)

---

## Рекомендованный порядок реализации

```
Phase 1 (P1 — immediate UX fixes):
  #3 — убрать source/confidence footers из 12 виджетов   ← clean widgets
  #2 — добавить AI summary к 7 оставшимся handlers       ← complete coverage

Phase 2 (P1 — completion state):
  #5 — fix live marker persistence                        ← terminal event + frontend filter
  #6 — ensure consistent post-run structure               ← ordering guarantee

Phase 3 (P2 — command surface cleanup):
  #7 — refactor hot actions (primary/secondary split)     ← UX improvement
  #8 — unified command vocabulary + surface sync          ← large refactor
```

---

## Файлы для изменений

### Phase 1
- `widgets/html/base.py` — disable CardMeta footer rendering
- `widgets/html/market_mood.py` — remove meta params
- `widgets/html/btc_analysis.py` — remove meta params
- `widgets/html/dex_alert.py` — remove meta params
- `widgets/html/whale_tracker.py` — remove meta params
- `widgets/html/indicators.py` — remove meta params
- `widgets/html/levels.py` — remove meta params
- `widgets/html/flow_pressure.py` — remove meta params
- `widgets/html/portfolio_analysis.py` — remove meta params
- `widgets/html/quick_stats.py` — remove meta params
- `widgets/html/narrative_pulse.py` — remove meta params
- `widgets/html/token_onchain.py` — remove meta params
- `widgets/html/snapshot.py` — remove meta params
- `widgets/html/idea_card.py` — remove confidence from subtitle
- `widgets/html/decision_trace.py` — remove confidence from badge
- `chat/services/trade_service.py` — add summary to trade_plan, pre_trade
- `chat/services/orders_service.py` — add summary to level_monitoring
- `chat/services/summary_service.py` — add summary to status, feed
- `workflows/analysis_workflow.py` — add summary to run_analyze
- `workflows/trade_plan_workflow.py` — add summary after setup

### Phase 2
- `activities/process_flow.py` — add isTerminal to done event payload
- `chat/handlers/state_emitters.py` — emit completion_marker event
- `frontend-vike/src/hooks/useProcessFlow.ts` — handle isTerminal, add timeout
- `frontend-vike/src/components/ProcessFlowCard.tsx` — verify done rendering

### Phase 3
- `chat/actions/navigation.py` — restructure hot commands
- `chat/help.py` — update COMMAND_CATALOG
- `chat/command_vocabulary.py` — NEW: unified command metadata
- `frontend-vike/src/components/WelcomeScreen.tsx` — update suggestions
- `chat/actions/quick_actions.py` — sync with vocabulary
- `templates/registry.py` — update trigger phrases
