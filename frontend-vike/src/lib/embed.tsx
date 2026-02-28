/**
 * RateXAI Trading Chat — Embeddable Entry Point
 *
 * This module is the entry for `npm run build:embed` (UMD + ESM bundles).
 * It exposes a `mount()` function that legacy apps can call to render
 * the chat inside any DOM container.
 *
 * ──────────────────────────────────────────────────────────────────────
 * Usage in legacy frontend (plain <script>):
 *
 *   <div id="ratexai-chat"></div>
 *   <script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
 *   <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
 *   <script src="/static/ratexai-chat.umd.js"></script>
 *   <script>
 *     RateXAIChat.mount('#ratexai-chat', {
 *       chainlitUrl: 'https://api.ratexai.com',
 *       theme: { '--rx-color-primary': '#ff6600' },
 *     });
 *   </script>
 *
 * ──────────────────────────────────────────────────────────────────────
 * Usage in a React host app (ESM import):
 *
 *   import { RateXAIChatWidget } from '@ratexai/trading-chat-ui/embed';
 *
 *   function App() {
 *     return <RateXAIChatWidget chainlitUrl="..." />;
 *   }
 *
 * ──────────────────────────────────────────────────────────────────────
 */

import React, { useEffect } from "react";
import ReactDOM from "react-dom/client";
import { RecoilRoot } from "recoil";
import { ChainlitAPI, ChainlitContext } from "@chainlit/react-client";
import { ChatView } from "@/components/ChatView";

// Import styles
import "@/styles/global.css";
import "@/styles/chat.css";
import "@/styles/widgets.css";

// ─── Types ────────────────────────────────────────────────────────────────

export interface MountOptions {
  /** Chainlit backend URL (defaults to current origin) */
  chainlitUrl?: string;
  /** CSS custom property overrides for theming */
  theme?: Record<string, string>;
  /** Container height (defaults to "600px") */
  height?: string;
  /** Callback when a trade execution action is triggered */
  onExecute?: (payload: Record<string, string>) => void;
  /** Callback when a navigate action is triggered */
  onNavigate?: (payload: Record<string, string>) => void;
}

// ─── React Widget Component ──────────────────────────────────────────────

export function RateXAIChatWidget({
  chainlitUrl,
  theme,
  height = "600px",
  onExecute,
  onNavigate,
}: MountOptions) {
  const serverUrl = chainlitUrl || window.location.origin;
  const apiClient = React.useMemo(
    () => new ChainlitAPI(serverUrl, "webapp"),
    [serverUrl],
  );

  // Apply theme overrides
  useEffect(() => {
    if (!theme) return;
    const root = document.documentElement;
    for (const [key, value] of Object.entries(theme)) {
      root.style.setProperty(key, value);
    }
    return () => {
      for (const key of Object.keys(theme)) {
        root.style.removeProperty(key);
      }
    };
  }, [theme]);

  // Wire custom events to callbacks
  useEffect(() => {
    const handleExecute = (e: Event) =>
      onExecute?.((e as CustomEvent).detail);
    const handleNavigate = (e: Event) =>
      onNavigate?.((e as CustomEvent).detail);

    if (onExecute) window.addEventListener("ratexai:execute", handleExecute);
    if (onNavigate)
      window.addEventListener("ratexai:navigate", handleNavigate);

    return () => {
      window.removeEventListener("ratexai:execute", handleExecute);
      window.removeEventListener("ratexai:navigate", handleNavigate);
    };
  }, [onExecute, onNavigate]);

  return (
    <RecoilRoot>
      <ChainlitContext.Provider value={apiClient}>
        <div className="rx-app" style={{ height }}>
          <ChatView />
        </div>
      </ChainlitContext.Provider>
    </RecoilRoot>
  );
}

// ─── Imperative mount() for non-React host apps ─────────────────────────

let root: ReactDOM.Root | null = null;

/**
 * Mount the RateXAI chat widget into a DOM element.
 *
 * @param selector - CSS selector or DOM element
 * @param options  - Configuration options
 * @returns unmount function
 */
export function mount(
  selector: string | HTMLElement,
  options: MountOptions = {},
): () => void {
  const container =
    typeof selector === "string"
      ? document.querySelector(selector)
      : selector;

  if (!container) {
    throw new Error(`[RateXAIChat] Container not found: ${selector}`);
  }

  root = ReactDOM.createRoot(container);
  root.render(<RateXAIChatWidget {...options} />);

  return () => {
    root?.unmount();
    root = null;
  };
}

/**
 * Unmount a previously mounted chat widget.
 */
export function unmount(): void {
  root?.unmount();
  root = null;
}

// ─── Default export for UMD global ──────────────────────────────────────

export default { mount, unmount, RateXAIChatWidget };
