# RateXAI — Deploy Guide (Vercel + Railway)

Architecture: **Frontend (Vercel)** → WebSocket → **Backend (Railway)**

Vercel не поддерживает WebSocket-серверы и long-running Python процессы,
поэтому бэкенд деплоится на Railway (бесплатный tier, поддерживает Docker + WS).

```
┌────────────────────┐          WebSocket/REST          ┌──────────────────────┐
│   Vercel (Frontend) │  ──── VITE_SERVER_URL ────▶     │  Railway (Backend)   │
│   React + Vite      │                                  │  FastAPI + Socket.IO │
│   Static hosting    │                                  │  Docker container    │
└────────────────────┘                                  └──────────────────────┘
```

---

## 1. Deploy Backend on Railway

### 1.1 Создай аккаунт
- Зайди на https://railway.app и авторизуйся через GitHub

### 1.2 Создай проект
```bash
# Вариант A: Через CLI
npm install -g @railway/cli
railway login
railway init                    # создаст проект
railway link                    # привяжет к текущей директории
```

Или через Dashboard: **New Project → Deploy from GitHub repo**

### 1.3 Настрой переменные окружения
В Railway Dashboard → твой сервис → **Variables**:

```
LLM_PROVIDER=demo                         # для тестов без API ключей
ANTHROPIC_API_KEY=sk-ant-...              # если хочешь Claude
CORS_ALLOWED_ORIGINS=https://your-app.vercel.app
FINANCIAL_LAYER_URL=http://localhost:8001  # заглушки, не используются
MARKET_DATA_URL=http://localhost:8002
ONCHAIN_DATA_URL=http://localhost:8003
NEWS_DATA_URL=http://localhost:8004
```

> Минимум для тестов: `LLM_PROVIDER=demo` — всё остальное опционально.

### 1.4 Деплой
```bash
railway up                      # деплоит из Dockerfile
```

Или через GitHub: каждый push в main автоматически деплоится.

### 1.5 Получи URL бэкенда
После деплоя Railway даст URL вида:
```
https://ratexai-backend-production-xxxx.up.railway.app
```

В Railway Dashboard → сервис → **Settings → Networking → Generate Domain**

---

## 2. Deploy Frontend on Vercel

### 2.1 Подключи репозиторий
- Зайди на https://vercel.com/new
- Импортируй GitHub-репозиторий `TradingAgenticChat`

### 2.2 Настройки проекта в Vercel Dashboard:

| Параметр | Значение |
|----------|----------|
| **Framework Preset** | Vite |
| **Root Directory** | `frontend-vike` |
| **Build Command** | `npm run build` |
| **Output Directory** | `dist` |

### 2.3 Переменные окружения
В Vercel Dashboard → Project → **Settings → Environment Variables**:

```
VITE_SERVER_URL = https://ratexai-backend-production-xxxx.up.railway.app
```

> Замени на реальный URL бэкенда из шага 1.5

### 2.4 Деплой
Нажми **Deploy**. Vercel автоматически:
1. Установит npm-зависимости
2. Запустит `npm run build`
3. Задеплоит `dist/` как статику с SPA-routing

---

## 3. Проверка

1. Открой URL Vercel в браузере
2. Должен появиться чат RateXAI с табами монет (ETH, BTC, SOL...)
3. В DevTools → Network → WS: должен быть WebSocket-коннект к Railway URL
4. Отправь сообщение "dashboard" — должен появиться виджет

### Troubleshooting

**WebSocket не подключается:**
- Проверь `VITE_SERVER_URL` в Vercel (должен быть с `https://`)
- Проверь что Railway сервис запущен (Railway Dashboard → Deployments)
- Проверь `CORS_ALLOWED_ORIGINS` в Railway — должен содержать домен Vercel

**Бэкенд падает при старте:**
- Railway → Deployments → View Logs
- Убедись, что Dockerfile запускает `uvicorn app:sio_app`

**"Waiting for agent..." бесконечно:**
- Бэкенд ещё стартует (~5-10 сек cold start)
- Или `VITE_SERVER_URL` указывает не туда

---

## 4. Локальная разработка

```bash
# Terminal 1: Backend
uvicorn app:sio_app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: Frontend (с proxy на localhost:8000)
cd frontend-vike && npm run dev

# Или одной командой:
make dev-all
```

Открой http://localhost:5175 — Vite proxy автоматически проксирует `/ws` и `/api`.

---

## 5. Альтернативные платформы для бэкенда

| Платформа | WebSocket | Docker | Free tier | Примечание |
|-----------|-----------|--------|-----------|------------|
| **Railway** | ✅ | ✅ | 500 часов/мес | Рекомендую |
| **Render** | ✅ | ✅ | Free web service | Спит после 15 мин неактивности |
| **Fly.io** | ✅ | ✅ | 3 shared VMs | Нужен `fly.toml` |
| **Google Cloud Run** | ✅ | ✅ | Free tier | WebSocket нужен HTTP/2 |
| **DigitalOcean App** | ✅ | ✅ | Нет | $5/мес минимум |

> **Vercel Functions** не подходят — нет WebSocket, timeout 60 сек.

---

## 6. Когда нужна база данных

Текущий стейт хранится в памяти Python-процесса. Для продакшена нужно:

1. **PostgreSQL** (Vercel Postgres / Railway Postgres) — профили, история, кредиты
2. **Redis** (Railway Redis) — сессии, кеш, rate limiting

Это Phase 2 из roadmap. Для тестов in-memory достаточно.
