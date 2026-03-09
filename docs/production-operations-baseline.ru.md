# Production Operations Baseline

## Required production environment

При `APP_ENV=production` сервис должен стартовать только если заданы:

- `CHAINLIT_AUTH_SECRET`
- `DATABASE_URL`
- `REDIS_URL`
- `FINANCIAL_LAYER_URL`
- `CORS_ALLOWED_ORIGINS`

И LLM-конфигурация должна быть non-demo:

- `LLM_PROVIDER=claude` + валидный `ANTHROPIC_API_KEY`, или
- `LLM_PROVIDER=qwen` + `QWEN_BASE_URL`, или
- `LLM_PROVIDER=auto` + хотя бы один production-safe provider.

## Release checklist

1. Backend suite green на Python 3.11.
2. `npm run lint && npm run build && npm run build:widget` green.
3. Проверен startup smoke `chainlit run app.py`.
4. Проверены `DATABASE_URL`, `REDIS_URL`, `FINANCIAL_LAYER_URL`.
5. Проверен выбранный LLM provider и отсутствие demo fallback.
6. Проверен billing ledger smoke (`free`, `charge`, `denied`).

## Incident triage

### LLM degraded / unexpected demo behavior

- проверить `APP_ENV`, `LLM_PROVIDER`, `ANTHROPIC_API_KEY`, `QWEN_BASE_URL`
- проверить логи provider selection / fallback
- в production demo fallback должен блокировать startup

### Billing mismatch

- проверить `chat_credit_ledger`
- проверить `billing_ledger_state` в UI
- проверить `request_id` / `idempotency_key`

### Execution issues

- проверить доступность `FINANCIAL_LAYER_URL`
- проверить HTTP 5xx/timeout в логах `execution.financial_layer`
- убедиться, что endpoint paths `/execute`, `/positions/{id}/cancel`, `/positions/{id}/stop`, `/positions/{id}/partial-close`, `/positions/{id}` поддерживаются execution service
