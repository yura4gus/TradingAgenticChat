import React from "react";
import ReactDOM from "react-dom/client";
import { ChainlitProvider } from "@/lib/ChainlitProvider";
import { ChatView } from "@/components/ChatView";
import "@/styles/global.css";
import "@/styles/chat.css";
import "@/styles/sidebar.css";
import "@/styles/widgets.css";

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
