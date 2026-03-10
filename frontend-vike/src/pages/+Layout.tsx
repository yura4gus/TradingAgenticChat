import React from "react";
import { ChatProvider } from "@/lib/ChatProvider";
import "@/styles/global.scss";
import "@/styles/chat.scss";
import "@/styles/widgets.scss";
import "@/styles/sidebar.scss";
import "@/styles/onboarding.scss";

/**
 * Root layout — wraps every page with the chat provider stack.
 *
 * Vike renders this layout around each +Page component.
 * ChatProvider sets up RecoilRoot + ChainlitContext so every
 * descendant can use useChatSession / useChatMessages / useChatInteract.
 */
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <ChatProvider>
      <div className="rx-app">{children}</div>
    </ChatProvider>
  );
}
