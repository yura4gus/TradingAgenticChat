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

Vite dev-сервер проксирует `/ws` и `/api` на `localhost:8000` (Chainlit).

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

## Зависимости

| Пакет                      | Назначение                              |
|----------------------------|-----------------------------------------|
| `@chainlit/react-client`   | WS-клиент к Chainlit (hooks + state)    |
| `react` / `react-dom`      | UI-фреймворк                            |
| `recoil`                   | State management (peer dep react-client) |
| `vike` / `vike-react`      | File-system routing + SPA/SSR           |
| `vite`                     | Bundler                                 |
