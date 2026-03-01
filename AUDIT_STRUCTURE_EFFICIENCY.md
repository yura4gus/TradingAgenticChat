# Сквозной аудит TradingAgenticChat (службы, процессы, перформанс, backend/frontend/widgets)

Дата: 2026-03-01

## 1) Executive Summary

Проект находится в состоянии **production-oriented demo**: архитектура уже достаточно зрелая для интеграции как отдельного модуля в основной продукт, но есть блокирующие зоны по качественным воротам, наблюдаемости и контрактам интеграций.

### Ключевой вывод

- Базовая модульность backend уже заметно улучшена (тонкий `app.py`, вынесенные `chat/*`), что снижает риски дальнейшего масштабирования.
- Основной технологический риск сейчас — **инженерный контур качества**: тестовый и lint-пайплайны не проходят «из коробки».
- По frontend есть два живых контура (`frontend/` и `frontend-vike/`), что полезно для миграции, но требует явной политики владения.
- По виджетам функциональное покрытие широкое, но сохраняется дублирование рендер-слоёв и неполная стандартизация контрактов.

---

## 2) Объём аудита (что проверено)

### Архитектура и код

- Backend orchestration: `app.py`, `chat/session_state.py`, `chat/handlers.py`, `chat/actions.py`.
- Шаблоны и маршрутизация: `templates/registry.py`.
- Контекстный слой: `context/snapshot.py`, `context/providers/*`.
- Интеграции: `integrations/*`, `mcp_bus/orchestrator.py`.
- Виджеты: `widgets/*_widget.py` + `widgets/html/*`.
- Frontend: `frontend/` и `frontend-vike/`.

### Проверки выполнения

- `python -m pytest -q`
- `python -m ruff check .`
- `npm run build` в `frontend/`
- `npm run build` в `frontend-vike/`

---

## 3) Системная карта (службы и слои)

### 3.1 Backend-домен и оркестрация

- `app.py` выполняет роль входной точки Chainlit и роутинга команд, без избыточной бизнес-логики.
- `chat/session_state.py` инкапсулирует session-переменные, инициализацию LLM/агентов/финансового слоя.
- `chat/handlers.py` содержит пользовательские сценарии и отрисовку HTML-виджетов.
- `chat/actions.py` — callback-обработчики UI-действий.

**Плюс:** реальный сдвиг в сторону thin bootstrap + feature-модули.

**Минус:** состояние (`_global_profile`, `_coin_contexts`) всё ещё in-memory и не готово к горизонтальному масштабированию.

### 3.2 Интеграционные службы

- MCP orchestration присутствует и активно используется в хендлерах.
- Интеграции вынесены в `integrations/` и имеют базовую абстракцию.
- Часть потока всё ещё держится на mock-сценариях (`mock/scenarios.py`) вместо внешних production-адаптеров.

### 3.3 Виджетный слой

- Масштаб покрытия высокий: markdown widgets + HTML widgets + frontend renderer.
- Есть зрелая HTML-линейка, но legacy markdown ещё остаётся в дереве и частично в потоке.

### 3.4 Frontend-контур

- `frontend/` успешно собирается и выглядит как более «минимальный/legacy-compatible» путь для Chainlit custom frontend.
- `frontend-vike/` собирается как полноценный UI-контур, но bundle крупный (~775 kB JS), что уже сигнал к оптимизации code splitting.

---

## 4) Аудит процессов (SDLC / CI / эксплуатация)

## 4.1 Тестовый процесс

Результат `pytest`:
- 232 теста проходят.
- 64 теста падают, и критически: причина системная — async-тесты запускаются без активного async-плагина (`pytest-asyncio` в рантайме не подхватился).

**Вывод:** пайплайн тестов формально существует, но не воспроизводим как стабильный quality gate.

## 4.2 Lint/статический контроль

Результат `ruff check .`:
- 149 нарушений.
- Значительная часть: `I001`, `E501`, `F841`, `E741`, `F541`.

**Вывод:** отсутствует «чистый baseline», из-за чего любые новые изменения затруднительно валидировать в CI как строгий gate.

## 4.3 Сборочный процесс frontend

- `frontend`: build проходит.
- `frontend-vike`: build проходит, но есть предупреждение о крупных чанках.

**Вывод:** сборка реплицируема, но performance budget для `frontend-vike` пока не зафиксирован.

---

## 5) Перформанс-аудит (практический)

## 5.1 Backend runtime

Прямых CPU/latency профилей в репозитории нет (нет встроенной observability-обвязки: метрик/trace-id/SLO).

Что видно уже сейчас:
- Поток heavily async/IO-oriented (MCP/провайдеры), но без явного таймаут- и retry-policy на уровне всей системы.
- Отсутствует единый слой деградации (circuit breaker / fallback routing) при проблемах внешних API.

## 5.2 Frontend runtime

- `frontend-vike` production bundle: ~774.94 kB JS (gzip ~244.87 kB).
- Для интерактивного чат-продукта это допустимо для внутреннего пилота, но может ухудшать TTI/LCP при cold start в production.

Рекомендуемые меры:
- ленивые импорты для тяжёлых виджетов;
- ручная декомпозиция чанков;
- фиксированный budget (например, warn > 350 kB gzip total JS).

## 5.3 Виджеты

Поскольку большинство виджетов рендерятся как payload (HTML + данные), основной риск перформанса — не сам шаблонизатор, а объём полезной нагрузки и частота обновлений.

Рекомендуемые меры:
- ограничить max payload size для одного виджета;
- добавить версионирование schema + упрощённые «compact» режимы;
- централизовать санитизацию/escape-policy.

---

## 6) Сквозная аналитика (что нужно для полного контура)

Чтобы система считалась полностью готовой к интеграции, нужен минимальный observability stack:

1. **Корреляционный идентификатор запроса** (session_id / trace_id) через backend → integration → widget event.
2. **Событийная аналитика**:
   - intent received,
   - template matched,
   - external provider call start/end,
   - widget rendered,
   - action callback clicked,
   - trade plan accepted/rejected.
3. **Операционные метрики**:
   - p50/p95 latency по каждому handler,
   - error rate по интеграциям,
   - доля fallback/mock сценариев,
   - credit-spend funnel.
4. **Аудит/комплаенс лог**:
   - decision trace для рекомендаций,
   - входные признаки и версия модели/промпта,
   - итоговые ограничения риска.

---

## 7) Backend-аудит: интеграционная готовность

## Сильные стороны

- Явно отделены lifecycle, session state, handlers, actions.
- Есть централизованный шаблонный роутинг.
- Доменная модель (assets/positions/trade plan/profile) уже формализована.

## Гэпы до «полностью завершенного продукта»

1. Нет persistent storage для ключевого state.
2. Нет формальной idempotency/transaction semantics для execution-операций.
3. Нет единого error taxonomy и стабильных API-кодов для внешней интеграции.
4. Недостаточно контрактных тестов на интеграции и schema-совместимость.

---

## 8) Frontend-аудит: интеграционная готовность

## Сильные стороны

- Оба фронтенда проходят сборку.
- Есть компонентный рендеринг и обработка widget-actions.
- В `frontend-vike` выделена современная UI-структура (chat/sidebar/widget renderer/hooks).

## Гэпы

1. Нужна стратегия «primary frontend / secondary frontend» и SLA владения.
2. Нужны e2e smoke-тесты пользовательских сценариев (chat -> widget -> action -> backend).
3. Нужен performance budget и мониторинг web vitals.
4. Нужна политика обратной совместимости по widget schema.

---

## 9) Аудит виджетов

## Текущий статус

- Покрытие по доменным карточкам высокое (market mood, token onchain, portfolio, risk, orders, decision trace и т.д.).
- Виджеты делятся на markdown и HTML версии.

## Риски

1. Дублирование логики рендера (две параллельные линии эволюции).
2. Риск дрейфа контрактов между backend payload и frontend renderer.
3. Отсутствие централизованного schema-registry с версионированием.

## Что нужно сделать

- Зафиксировать canonical widget contracts (JSON schema + version).
- Оставить один основной рендер-путь, второй — как compatibility layer с конечной датой deprecation.
- Добавить snapshot/e2e тесты «payload -> visual render».

---

## 10) Готовность к интеграции в основной проект (итоговая оценка)

### Сводный статус по направлениям

- Архитектурная декомпозиция backend: **7/10**
- Качество и CI-гейты: **4/10**
- Интеграционные контракты: **5/10**
- Frontend зрелость: **6/10**
- Виджетная согласованность: **6/10**
- Наблюдаемость и сквозная аналитика: **3/10**

**Итого (взвешенно): 5.2/10** — интеграция возможна в режиме controlled pilot, но не как «полностью завершённый production-модуль».

---

## 11) План доведения до production-ready

## Фаза P0 (1–2 недели)

1. Починить quality gates:
   - стабилизировать async-тесты (`pytest-asyncio` + конфиг),
   - снизить ruff-ошибки до управляемого baseline,
   - включить обязательный CI check.
2. Ввести correlation id и базовые telemetry events.
3. Утвердить один primary frontend.

## Фаза P1 (2–4 недели)

1. Ввести persistent session/domain state (Redis/Postgres).
2. Зафиксировать widget schema registry (v1) и backward compatibility policy.
3. Добавить e2e smoke для критичного пользовательского контура.

## Фаза P2 (4–6 недель)

1. Вынести execution в устойчивый integration contract (idempotency/error taxonomy/retry policy).
2. Добавить SLO/SLI дашборды.
3. Провести нагрузочный прогон и оптимизацию frontend bundle.

---

## 12) Definition of Done для «полностью завершенного продукта»

Продукт считается готовым к полноценной интеграции, когда одновременно выполнены условия:

1. `pytest` и `ruff` проходят в CI без ручных обходов.
2. Все критичные user flows покрыты e2e smoke.
3. Все виджеты работают через версионированный schema-contract.
4. State персистентен и восстанавливаем между инстансами.
5. Есть end-to-end observability: trace + metrics + audit log.
6. Есть регламент release/rollback и owner-матрица по backend/frontend/integrations.

