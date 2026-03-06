/**
 * RateXAI Trading Chat — Embeddable Entry Point
 *
 * Exports:
 *   - RateXAIChatWidget  — React component (self-contained with own Recoil + API)
 *   - mount() / unmount()  — Imperative API for non-React hosts
 *
 * Supports multiple independent instances on the same page.
 * Each instance gets its own RecoilRoot + ChainlitAPI client.
 *
 * ──────────────────────────────────────────────────────────────────────
 * Usage (script tag):
 *
 *   <div id="ratexai-chat"></div>
 *   <script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
 *   <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
 *   <link rel="stylesheet" href="@ratexai/chat-widget/style.css" />
 *   <script src="@ratexai/chat-widget/ratexai-chat.umd.js"></script>
 *   <script>
 *     RateXAIChat.mount('#ratexai-chat', {
 *       chainlitUrl: 'https://api.ratexai.com',
 *       theme: { '--rx-color-primary': '#ff6600' },
 *     });
 *   </script>
 *
 * ──────────────────────────────────────────────────────────────────────
 * Usage (React):
 *
 *   import { RateXAIChat } from '@ratexai/chat-widget';
 *   import '@ratexai/chat-widget/style.css';
 *
 *   <RateXAIChat chainlitUrl="..." onReady={() => console.log('ready')} />
 *
 * ──────────────────────────────────────────────────────────────────────
 */

import React, { useEffect, useRef } from "react";
import ReactDOM from "react-dom/client";
import { RecoilRoot } from "recoil";
import { ChainlitAPI, ChainlitContext } from "@chainlit/react-client";
import { ChatView } from "@/components/ChatView";

// Import styles (extracted to style.css by Vite build)
import "@/styles/global.scss";
import "@/styles/chat.scss";
import "@/styles/sidebar.scss";
import "@/styles/widgets.scss";
import "@/styles/onboarding.scss";

// ─── Types ────────────────────────────────────────────────────────────────

export interface MountOptions {
  /** Chainlit backend URL (defaults to current origin). */
  chainlitUrl?: string;
  /** CSS custom property overrides — applied to the widget container, not :root. */
  theme?: Record<string, string>;
  /** Container height (defaults to "600px"). */
  height?: string;
  /** Extra CSS class names for the widget root. */
  className?: string;
  /** Compact mode — hides sidebar & simplifies header for drawer/embed usage. */
  compact?: boolean;
  /** Callback when the widget is mounted and connected. */
  onReady?: () => void;
  /** Callback when an unrecoverable error occurs. */
  onError?: (error: Error) => void;
  /** Callback when a trade execution action fires. */
  onExecute?: (payload: Record<string, string>) => void;
  /** Callback when a navigation action fires. */
  onNavigate?: (payload: Record<string, string>) => void;
}

// ─── React Widget Component ──────────────────────────────────────────────

/**
 * Self-contained chat widget.
 * Each instance creates its own RecoilRoot + ChainlitAPI (no singletons).
 * Theme overrides are scoped to this instance's container, not :root.
 */
export function RateXAIChatWidget({
  chainlitUrl,
  theme,
  height = "600px",
  className,
  compact,
  onReady,
  onError,
  onExecute,
  onNavigate,
}: MountOptions) {
  const serverUrl =
    chainlitUrl ||
    (typeof window !== "undefined" ? window.location.origin : "");
  const containerRef = useRef<HTMLDivElement>(null);
  const readyFired = useRef(false);

  // Per-instance API client — never shared across instances.
  const apiClient = React.useMemo(
    () => new ChainlitAPI(serverUrl, "webapp"),
    [serverUrl],
  );

  // Apply theme overrides to the WIDGET CONTAINER (not :root).
  // This prevents theme leaking into the host app.
  useEffect(() => {
    if (!theme || !containerRef.current) return;
    const el = containerRef.current;
    for (const [key, value] of Object.entries(theme)) {
      el.style.setProperty(key, value);
    }
    return () => {
      for (const key of Object.keys(theme)) {
        el.style.removeProperty(key);
      }
    };
  }, [theme]);

  // Fire onReady once after first render
  useEffect(() => {
    if (!readyFired.current) {
      readyFired.current = true;
      onReady?.();
    }
  }, [onReady]);

  // Scoped custom event listeners — on the container, not window.
  // This prevents cross-instance event leaks.
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const handleExecute = (e: Event) =>
      onExecute?.((e as CustomEvent).detail);
    const handleNavigate = (e: Event) =>
      onNavigate?.((e as CustomEvent).detail);

    if (onExecute) el.addEventListener("ratexai:execute", handleExecute);
    if (onNavigate) el.addEventListener("ratexai:navigate", handleNavigate);

    return () => {
      el.removeEventListener("ratexai:execute", handleExecute);
      el.removeEventListener("ratexai:navigate", handleNavigate);
    };
  }, [onExecute, onNavigate]);

  // Global error handler for uncaught React errors
  useEffect(() => {
    if (!onError) return;
    const handler = (e: ErrorEvent) => onError(e.error);
    window.addEventListener("error", handler);
    return () => window.removeEventListener("error", handler);
  }, [onError]);

  const classes = ["rx-app", className].filter(Boolean).join(" ");

  return (
    <RecoilRoot>
      <ChainlitContext.Provider value={apiClient}>
        <div ref={containerRef} className={classes} style={{ height }}>
          <ChatView compact={compact} />
        </div>
      </ChainlitContext.Provider>
    </RecoilRoot>
  );
}

// ─── Multi-instance mount() for non-React host apps ─────────────────────

/** Tracks all mounted instances by container element. */
const instances = new WeakMap<Element, ReactDOM.Root>();

/**
 * Mount the RateXAI chat widget into a DOM element.
 * Supports multiple simultaneous instances on the same page.
 *
 * @param selector - CSS selector string or DOM element
 * @param options  - Configuration options
 * @returns cleanup function that unmounts this instance
 */
export function mount(
  selector: string | HTMLElement,
  options: MountOptions = {},
): () => void {
  if (typeof document === "undefined") {
    throw new Error(
      "[RateXAIChat] mount() requires a browser environment. " +
        "Use dynamic import or clientOnly() in SSR frameworks.",
    );
  }

  const container =
    typeof selector === "string"
      ? document.querySelector(selector)
      : selector;

  if (!container) {
    throw new Error(`[RateXAIChat] Container not found: ${selector}`);
  }

  // Prevent double-mounting on the same container
  if (instances.has(container)) {
    console.warn(
      "[RateXAIChat] Container already has a mounted widget. Unmounting previous instance.",
    );
    instances.get(container)!.unmount();
  }

  const root = ReactDOM.createRoot(container);
  root.render(<RateXAIChatWidget {...options} />);
  instances.set(container, root);

  return () => {
    root.unmount();
    instances.delete(container);
  };
}

/**
 * Unmount widget from a specific container.
 * If no selector given, unmounts nothing (use the cleanup from mount()).
 */
export function unmount(selector?: string | HTMLElement): void {
  if (!selector || typeof document === "undefined") return;
  const container =
    typeof selector === "string"
      ? document.querySelector(selector)
      : selector;
  if (!container) return;
  const root = instances.get(container);
  if (root) {
    root.unmount();
    instances.delete(container);
  }
}

// ─── Default export for UMD global ──────────────────────────────────────

export default { mount, unmount, RateXAIChatWidget };
