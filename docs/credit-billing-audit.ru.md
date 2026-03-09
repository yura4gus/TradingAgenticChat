# Credit Billing Audit (End-to-End)

Дата: 2026-03-08

## 1) Что было нестабильно (до рефакторинга)

- Списание кредитов было размазано по нескольким слоям (`app.py`, `chat/actions.py`, `chat/handlers.py`).
- В части сценариев после списания не всегда гарантировался единый post-step (`update_profile` + `send_credits_state`).
- Не было единой idempotency-защиты от повторного списания в рамках одного logical request.
- Не было централизованного credit ledger (immutable журнала списаний).
- Frontend cost hints были захардкожены и могли расходиться с backend-логикой.

## 2) Что сделано

### Backend billing core

- Добавлен модуль `chat/billing.py`:
  - `ensure_can_run(...)` — единый pre-check (deposit + affordability).
  - `charge_task(...)` — единая точка списания, эмиссии credit state, ledger записи.
  - `run_billed(...)` — deterministic lifecycle `authorize -> execute -> charge`.
  - idempotency key support (`billing_charge_keys`) для защиты от двойного charge.

### Ledger + persistence

- Добавлено хранение ledger в сессии (`credit_ledger`, tail 200).
- Добавлена таблица `chat_credit_ledger` в `chat/database.py`.
- Добавлен метод `append_credit_ledger(...)` для immutable журнала списаний.

### Интеграция в командные потоки

- `app.py` explicit paid intents (`analyze`, `snapshot`, `trade_plan`) переведены на `run_billed(...)`.
- `chat/actions.py`:
  - `hot_command` paid paths (`plan`, `analyze`, `snapshot`) -> `run_billed(...)`.
  - `qa_daily_alpha` -> `run_billed(...)`.
  - `generate_setup` -> `run_billed(...)`.
  - `_execute_template(...)` -> `ensure_can_run(...)` + `charge_task(...)`.
- `chat/handlers.py` natural-language paid paths -> `run_billed(...)`.

### Frontend credit sync

- `send_credits_state` теперь отдает `commandCosts`.
- `frontend-vike/src/components/ChatView.tsx` читает `commandCosts` и обновляет cost hints в quick actions из backend state.

## 3) Проверенный сценарный матрикс

- Платные команды: `analyze`, `snapshot`, `plan` — **charge после успешного handler**.
- Бесплатные команды: `dashboard`, `feed`, `orders`, `status` — **без charge**.
- Template flow — **единый authorize+charge через billing core**.
- Fallback/NL flow — **paid ветки идут через billing core**.
- Повторный charge по одному idempotency key — **блокируется**.

## 4) Тесты

- Новый тест: `tests/test_billing_flow.py` (idempotency, deny on no credits, successful charge).
- Существующие routing/pipeline/widget/live smoke тесты прогнаны после рефакторинга.
- Для окружения Python < 3.11 добавлены корректные skip guards в live/billing-credit тестах.

## 5) Что еще осталось (следующий шаг)

- Довести execution-specific billing policy (если потребуется отдельная тарификация confirm/partial/cancel).
- Добавить integration-test с реальным `chat_credit_ledger` (DB-enabled path).
- Добавить UI-панель последних billing events (из `billing_ledger_state`) для дебага спорных кейсов.
