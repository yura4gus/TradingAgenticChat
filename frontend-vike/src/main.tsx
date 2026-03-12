import { initSentry } from "@/lib/sentry";

initSentry();

import React from "react";
import ReactDOM from "react-dom/client";
import { ChatProvider } from "@/lib/ChatProvider";
import { ChatView } from "@/components/ChatView";
import "@/styles/global.scss";
import "@/styles/chat.scss";
import "@/styles/sidebar.scss";
import "@/styles/widgets.scss";
import "@/styles/onboarding.scss";

/**
 * Application entry point.
 *
 * Renders the chat UI inside #root.
 * ChatProvider sets up RecoilRoot + ChatContext so the whole
 * tree can use useChatSession / useChatMessages / useChatInteract.
 */
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ChatProvider>
      <div className="rx-app">
        <ChatView />
      </div>
    </ChatProvider>
  </React.StrictMode>,
);
