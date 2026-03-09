# Live Model Smoke (Sonnet)

Минимальный живой smoke-контур для проверки, что pipeline может работать с реальной моделью.

## Переменные окружения

- `RUN_LIVE_MODEL_SMOKE=1`
- `ANTHROPIC_API_KEY=<real_key>`
- `CLAUDE_MODEL=claude-sonnet-4-20250514` (или актуальная Sonnet)

## Запуск

```bash
python3 -m pytest --no-cov -m live_model tests/test_live_model_smoke.py
```

## Что проверяется

- Инициализация Claude provider через `llm.factory`.
- Реальный inference-вызов к Sonnet.
- Наличие непустого ответа модели.

Это smoke-тест. Полные E2E сценарии (dashboard/pre-trade/risk-overview) добавляются следующим шагом.

## Live E2E (pre-trade)

```bash
python3 -m pytest --no-cov -m live_model tests/test_live_e2e_scenarios.py
```

Проверяется реальный pipeline `pre_trade`:

- сбор snapshot через MCP,
- генерация trade setup через live Sonnet,
- наличие итоговых payloads `SNAPSHOT`, `SETUP`, `CONFIRM`.

Дополнительно можно прогнать несколько циклов для грубой оценки latency:

```bash
RUN_LIVE_MODEL_SMOKE=1 LIVE_E2E_RUNS=3 python3 -m pytest --no-cov -m live_model tests/test_live_e2e_scenarios.py -s
```

Тест печатает `median` и `p95` total latency (по stage metrics) для `pre_trade`.

Также формируется артефакт:

- `reports/live_e2e_report.json`
- `reports/live_e2e_report.md`

В нем сохраняются stage latency и widget completeness (доля непустых полей) для live прогонов.
