# RateXAI Trading Chat — Custom Vike React Frontend

Полностью кастомный React-фронтенд чата на базе **Vike** (file-system routing) + **@chainlit/react-client** (WebSocket к Chainlit). Шаблон для встраивания в легаси-фронтенд RateXAI.

## Архитектура

```
frontend-vike/
├── src/
│   ├── pages/                  # Vike file-system routing
│   │   ├── +config.ts          # SPA mode (ssr: false)
│   │   ├── +Layout.tsx         # Root layout (ChainlitProvider)
│   │   ├── +Head.tsx           # <head> meta + fonts
│   │   ├── index/+Page.tsx     # / → redirect to /chat
│   │   └── chat/+Page.tsx      # /chat → ChatView
│   ├── components/
│   │   ├── ChatView.tsx        # Main chat interface (session, messages, input)
│   │   ├── ChatInput.tsx       # Message composer with auto-resize
│   │   ├── MessageBubble.tsx   # Single message renderer (text or HTML widget)
│   │   ├── WidgetRenderer.tsx  # Server-generated HTML widget injector
│   │   ├── ConnectionStatus.tsx# WS connection indicator
│   │   └── WelcomeScreen.tsx   # Empty-state with suggestion chips
│   ├── hooks/
│   │   └── useWidgetAction.ts  # data-action click handler
│   ├── lib/
│   │   ├── ChainlitProvider.tsx# RecoilRoot + ChainlitContext setup
│   │   └── embed.tsx           # Embeddable mount() for legacy apps
│   └── styles/
│       ├── global.css          # CSS tokens + reset
│       ├── chat.css            # Chat layout styles
│       └── widgets.css         # Widget-specific styles
├── vite.config.ts              # Vite + Vike config (dev proxy, embed build)
├── tsconfig.json
├── package.json
└── index.html
```

## Быстрый старт (dev)

```bash
# 1. Запустить Chainlit backend
cd /path/to/TradingAgenticChat
chainlit run app.py -w

# 2. Запустить Vike frontend
cd frontend-vike
npm install
npm run dev
# → http://localhost:5175/chat
```

> Если вы уже находитесь в `frontend-vike`, **не выполняйте** `cd frontend-vike` повторно.
> Быстрая альтернатива из корня репозитория:
>
> ```bash
> npm --prefix frontend-vike install
> npm --prefix frontend-vike run dev
> ```

Vite dev-сервер проксирует `/ws` и `/api` на `localhost:8000` (Chainlit).

## Troubleshooting локального запуска

### `npm ERR! ETARGET ... @chainlit/react-client@^0.5.0`

Это означает, что у вас локально старая версия `package.json`.

1. Убедитесь, что в `frontend-vike/package.json` указан `"@chainlit/react-client": "latest"`.
2. Подтяните свежие изменения из репозитория (`git pull`).
3. Переустановите зависимости:

```bash
rm -rf frontend-vike/node_modules frontend-vike/package-lock.json
npm --prefix frontend-vike install
```

### `sh: vite: command not found`

Обычно это следствие неуспешного `npm install`. После успешной установки зависимостей команда `npm run dev` будет находить `vite` из локального `node_modules/.bin`.

## Сборка

### SPA (для деплоя рядом с Chainlit или standalone)

```bash
npm run build
# → dist/client/  (статика)
```

### Embed-бандл (для встраивания в легаси RateXAI)

```bash
npm run build:embed
# → dist/embed/ratexai-chat.umd.js   (UMD, глобал RateXAIChat)
# → dist/embed/ratexai-chat.es.js    (ESM import)
```

## Интеграция в легаси-фронт

### Вариант 1: `<script>` тег (UMD)

```html
<!-- React уже есть на странице? Используйте его. Если нет: -->
<script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
<script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>

<div id="ratexai-chat" style="height: 700px"></div>
<script src="/static/ratexai-chat.umd.js"></script>
<script>
  const unmount = RateXAIChat.mount('#ratexai-chat', {
    chainlitUrl: 'https://api.ratexai.com',
    height: '100%',
    theme: {
      '--rx-color-primary': '#ff6600',
      '--rx-color-bg': '#1a1a2e',
    },
    onExecute: (payload) => {
      console.log('Trade execute:', payload);
      // Перенаправить в финансовый слой легаси-приложения
    },
    onNavigate: (payload) => {
      console.log('Navigate:', payload);
      // Открыть страницу актива в легаси-роутере
    },
  });

  // Позже: unmount() для удаления
</script>
```

### Вариант 2: ESM import (React host)

```tsx
import { RateXAIChatWidget } from '@ratexai/trading-chat-ui/embed';

function TradingPage() {
  return (
    <RateXAIChatWidget
      chainlitUrl="https://api.ratexai.com"
      height="calc(100vh - 64px)"
      onExecute={(payload) => executeTrade(payload)}
      onNavigate={(payload) => router.push(`/asset/${payload.asset}`)}
    />
  );
}
```

## Кастомизация

### Тема (CSS-переменные)

Все цвета, шрифты и отступы определены как CSS custom properties в `global.css`.
Полный список переменных соответствует `widgets/html/tokens.py` в бэкенде.

```css
:root {
  --rx-color-bg: #0d1117;
  --rx-color-primary: #58a6ff;
  --rx-color-buy: #3fb950;
  --rx-color-sell: #f85149;
  /* ... см. src/styles/global.css */
}
```

### Widget Actions

Виджеты из Python-бэкенда содержат кнопки с `data-action="..."`. Типы:

| Action     | Описание                        | Payload                |
|------------|---------------------------------|------------------------|
| `navigate` | Переход к активу/view           | `{ asset, view }`      |
| `execute`  | Исполнение сделки               | `{ planId }`           |
| `callback` | Отправить сообщение агенту      | `{ message }`          |
| `toggle`   | Развернуть/свернуть секцию      | `{ target }`           |
| `external` | Открыть внешнюю ссылку          | `{ url }`              |

В embed-режиме `execute` и `navigate` пробрасываются через `CustomEvent`:

```js
window.addEventListener('ratexai:execute', (e) => {
  console.log(e.detail); // { planId: "..." }
});
```

### Добавление новых страниц

Vike использует file-system routing. Чтобы добавить страницу:

```
src/pages/
  portfolio/
    +Page.tsx    ← /portfolio
  settings/
    +Page.tsx    ← /settings
```

## Деплой на Vercel

### Быстрый старт (CLI)

```bash
# 1. Установить Vercel CLI
npm i -g vercel

# 2. Из директории frontend-vike:
cd frontend-vike
vercel

# Vercel автоматически определит:
#   Framework:        Vite
#   Build Command:    npm run build
#   Output Directory: dist/client
```

### Через GitHub (автодеплой)

1. Подключить репозиторий в [Vercel Dashboard](https://vercel.com/new)
2. **Root Directory** → `frontend-vike`
3. **Framework Preset** → Vite
4. **Environment Variables** → добавить:

| Variable               | Value                                      | Описание                                |
|------------------------|--------------------------------------------|-----------------------------------------|
| `VITE_CHAINLIT_URL`    | `https://your-chainlit-backend.example.com`| URL бэкенда (WebSocket + REST)          |
| `CHAINLIT_BACKEND_URL` | `your-chainlit-backend.example.com`        | Хост без протокола (для rewrites)       |

5. Deploy!

### Что происходит при деплое

```
vercel.json конфигурирует:
├── Build: npm run build → dist/client/ (SPA статика)
├── Rewrites:
│   ├── /api/*       → proxy к CHAINLIT_BACKEND_URL  (REST)
│   ├── /project/*   → proxy к CHAINLIT_BACKEND_URL  (config)
│   └── /*           → /index.html                   (SPA fallback)
├── Headers:
│   ├── X-Frame-Options: SAMEORIGIN
│   └── Cache-Control: immutable (для /assets/)
└── Env: VITE_CHAINLIT_URL → baked в JS bundle при сборке
```

### WebSocket подключение

Vercel rewrites **не поддерживают WebSocket**. `@chainlit/react-client` подключается напрямую к `VITE_CHAINLIT_URL` для WebSocket — это правильное поведение.

Для этого на Chainlit-бэкенде должен быть разрешён CORS:

```toml
# .chainlit/config.toml
[project]
allow_origins = ["https://your-app.vercel.app"]
```

Для тестов можно использовать `allow_origins = ["*"]`.

### Где деплоить Chainlit-бэкенд

Chainlit — это WebSocket-сервер на Python. Варианты:

| Платформа       | Подходит?  | Примечание                         |
|-----------------|------------|------------------------------------|
| Railway         | Отлично    | WebSocket из коробки               |
| Render          | Отлично    | Бесплатный tier, WS поддержка      |
| Fly.io          | Отлично    | Глобальный edge, WS нативно        |
| AWS EC2 / ECS   | Отлично    | Полный контроль                    |
| Vercel          | Нет        | Serverless, нет persistent WS      |

### Пример: Railway деплой бэкенда

```bash
# В корне TradingAgenticChat:
railway init
railway up
# → получить URL: https://tradingchat-xxx.up.railway.app
# → вставить в Vercel env: VITE_CHAINLIT_URL и CHAINLIT_BACKEND_URL
```

## Зависимости

| Пакет                      | Назначение                              |
|----------------------------|-----------------------------------------|
| `@chainlit/react-client`   | WS-клиент к Chainlit (hooks + state)    |
| `react` / `react-dom`      | UI-фреймворк                            |
| `recoil`                   | State management (peer dep react-client) |
| `vike` / `vike-react`      | File-system routing + SPA/SSR           |
| `vite`                     | Bundler                                 |
