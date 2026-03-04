import React from "react";
import ReactDOM from "react-dom/client";
import { ChainlitProvider } from "@/lib/ChainlitProvider";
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
 * ChainlitProvider sets up RecoilRoot + ChainlitContext so the whole
 * tree can use useChatSession / useChatMessages / useChatInteract.
 */
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ChainlitProvider>
      <div className="rx-app">
        <ChatView />
      </div>
    </ChainlitProvider>
  </React.StrictMode>,
);
