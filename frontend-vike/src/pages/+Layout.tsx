import React from "react";
import { ChainlitProvider } from "@/lib/ChainlitProvider";
import "@/styles/global.scss";
import "@/styles/chat.scss";
import "@/styles/widgets.scss";
import "@/styles/sidebar.scss";
import "@/styles/onboarding.scss";

/**
 * Root layout — wraps every page with the Chainlit provider stack.
 *
 * Vike renders this layout around each +Page component.
 * ChainlitProvider sets up RecoilRoot + ChainlitContext so every
 * descendant can use useChatSession / useChatMessages / useChatInteract.
 */
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <ChainlitProvider>
      <div className="rx-app">{children}</div>
    </ChainlitProvider>
  );
}
