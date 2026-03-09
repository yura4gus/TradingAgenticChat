# Feature Audit + Next-Step Roadmap

Документ фиксирует следующий шаг после стабилизации UI/виджетов: аудит текущих фичей и практический план улучшений по best practices.

## 1) Текущее состояние (краткий аудит)

### Что уже хорошо

- Чатовый runtime и action lifecycle стабильны (Chainlit + кастомный frontend).
- Виджеты стандартизированы и рендерятся в едином backend-пайплайне (`widgets/html/*`).
- Есть request-state трейс и staged loading (особенно для multi-widget сценариев).
- Базовые user flows покрыты: dashboard, analyze/snapshot, trade plan, status, risk, feed, ideas, compare.
- Есть credit gating, session context, asset context switch.

### Главные проблемные зоны

1. **Cross-frontend parity** (Chainlit vs custom UI) еще не 100% детерминирована.
2. **Thinking UX** стабилизирован, но нужен единый стандарт для всех edge-cases (первый виджет, multi-step, done state).
3. **Intent routing quality** местами хрупкая (help/analyze/template ambiguity).
4. **Agent orchestration** пока неформализована как единый pipeline с контрактами.
5. **E2E качества** (live model + latency budget + reliability gates) еще не систематизировано.

## 2) Что внедрять в первую очередь (high impact)

### A. UX/Frontend reliability baseline

Цель: убрать визуальные расхождения и unstable behavior на уровне продукта.

- Ввести `strict widget parity mode` (единый источник стилей только из `widgets/html/base.py`).
- Зафиксировать один стандарт поведения thinking для всех multi-widget flow:
  - до первого ассистент-результата — inline в потоке;
  - после первого результата — docked progress-блок над quick actions;
  - при done — мгновенное скрытие.
- Добавить визуальный regression checklist по 10 ключевым сценариям.

KPI:
- 0 критичных расхождений между Chainlit/custom для top-12 виджетов.
- 0 кейсов перекрытия/обрезания thinking на desktop/mobile.

### B. Intent routing hardening

Цель: исключить ошибки маршрутизации и неожиданные heavy-flow на простые вопросы.

- Вынести help/commands intents в отдельный explicit router слой с highest priority.
- Разделить `analyze` vs `snapshot` на уровне словаря интентов и action callbacks.
- Добавить `intent_decision_log` (query -> route -> handler) в structured logs.

KPI:
- <1% misroute на тестовом наборе интентов.
- `What can you do?` и RU-аналог всегда instant/help flow.

### C. Multi-widget orchestration contract

Цель: чтобы любой сценарий с 2+ виджетами имел прозрачную последовательность.

- Единый интерфейс стадий: `Collecting -> Building <widget> -> ... -> Ready`.
- Для всех шаблонов `template.name` прокидывать request meta (`request_id`, `request_kind`) и строить стадии в handler.
- Запрет «batch without progress» для multi-widget handlers.

KPI:
- 100% multi-widget сценариев имеют последовательный progress trace.

## 3) Product/AI improvements (после baseline)

### D. Agent pipeline upgrade

Опирается на `docs/agent-pipeline-architecture.ru.md`:

- Router + Planner + Orchestrator + Widget Assembler.
- Привязка widget prompt map к owner-agent и schema validation.
- Деградация при сбоях источников: partial output, fallback strategy.

KPI:
- Уменьшение latency p95 без потери полноты виджетов.
- Рост полноты заполнения полей виджетов на live model.

### E. Quality gates and observability

- Contract tests для widget payload schemas.
- Scenario E2E тесты (dashboard, pre-trade, risk overview, quick research).
- Live-model test marker (Sonnet) + latency/report.
- Метрики request lifecycle: `intent`, `handler`, `stage`, `latency_ms`, `fallback_used`.

KPI:
- E2E pass rate > 95% по критическим сценариям.
- p95 time-to-first-widget и p95 time-to-final-response в SLA.

## 4) План выполнения (4 итерации)

### Iteration 1 (3-4 дня): UX Stabilization

1. Завершить parity-mode для всех виджетов.
2. Финализировать thinking placement logic (inline -> dock).
3. Добавить визуальный regression checklist + smoke run.

**DoD:**
- На 10 сценариях нет визуальных регрессий и overlap.

### Iteration 2 (3-4 дня): Routing Hardening

1. Вынести explicit intent map для help/commands/analyze/snapshot.
2. Добавить intent decision logs + mini test suite на ambiguous queries.
3. Зафиксировать command catalog как canonical help response.

**DoD:**
- Misroute кейсы не воспроизводятся на фиксированном наборе запросов.

### Iteration 3 (1 неделя): Orchestration Standard

1. Привести все multi-widget handlers к единым request stages.
2. Добавить stage naming convention и progress policy.
3. Подготовить контракт для будущего Router/Planner migration.

**DoD:**
- Любой 2+ widget flow дает прозрачный staged progress.

### Iteration 4 (1-2 недели): Agent Pipeline + E2E

1. Реализовать первый vertical slice нового pipeline (`dashboard`).
2. Включить live model smoke (Sonnet) и performance report.
3. Провести regression и hardening перед production rollout.

**DoD:**
- Dashboard проходит полный цикл на live model с валидными виджетами и SLA.

## 5) Бэклог best-practice фичей (после текущего шага)

1. **Intent confidence + clarification fallback** (когда интент неоднозначен).
2. **Widget schema versioning** (`v1`, `v2`) и backward compatibility.
3. **Deterministic replay mode** для debugging сложных сессий.
4. **Latency budget manager** (таймауты/параллельность/кэш на уровне orchestrator).
5. **UX transparency panel** (показывать источники данных и confidence по виджету).

## 6) Следующее действие (операционное)

Рекомендуемый immediate next step:

- начать **Iteration 1** и закрыть ее полностью: parity + thinking placement + regression checklist.

После закрытия Iteration 1 — переходить к routing hardening (Iteration 2).
