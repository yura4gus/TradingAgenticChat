/**
 * @ratexai/chat-widget — TypeScript declarations.
 *
 * SSR safety: All exports are safe to import in SSR environments.
 * Browser APIs are guarded at runtime. For SSR frameworks (Vike, Next.js),
 * use dynamic imports or clientOnly() to prevent server-side rendering
 * of React components that require the DOM.
 */

import React from "react";

// ─── Options ──────────────────────────────────────────────────────

export interface MountOptions {
  /** Chainlit backend URL (defaults to current origin). */
  chainlitUrl?: string;
  /** CSS custom property overrides applied to widget container (not :root). */
  theme?: Record<string, string>;
  /** Container height (default "600px"). */
  height?: string;
  /** Extra CSS class names for the widget root element. */
  className?: string;
  /** Compact mode — hides sidebar & simplifies header for drawer/embed usage. */
  compact?: boolean;
  /** Fired once after the widget mounts and connects. */
  onReady?: () => void;
  /** Fired on unrecoverable error. */
  onError?: (error: Error) => void;
  /** Callback when a trade execution action fires. */
  onExecute?: (payload: Record<string, string>) => void;
  /** Callback when a navigation action fires. */
  onNavigate?: (payload: Record<string, string>) => void;
}

// ─── Drawer Options ───────────────────────────────────────────────

export interface DrawerOptions extends MountOptions {
  /** Which side of the screen the drawer slides from. Default: "right". */
  position?: "right" | "left";
  /** Drawer panel width. Default: "400px". */
  width?: string;
  /** Whether the drawer starts open. Default: false. */
  defaultOpen?: boolean;
  /** Custom FAB icon (React node). Default: chat bubble SVG. */
  fabIcon?: React.ReactNode;
  /** Custom FAB aria-label. Default: "Open chat". */
  fabLabel?: string;
  /** Callback when drawer opens. */
  onOpen?: () => void;
  /** Callback when drawer closes. */
  onClose?: () => void;
  /** Z-index for the drawer layer. Default: 9999. */
  zIndex?: number;
  /** Offset from bottom edge for FAB. Default: "24px". */
  fabBottom?: string;
  /** Offset from side edge for FAB. Default: "24px". */
  fabSide?: string;
}

// ─── React Component (full-page) ─────────────────────────────────

/**
 * Self-contained React chat widget.
 * Each instance gets its own RecoilRoot + ChainlitAPI client.
 *
 * @example
 * import { RateXAIChat } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 *
 * function App() {
 *   return (
 *     <RateXAIChat
 *       chainlitUrl="https://api.example.com"
 *       onReady={() => console.log('Widget ready')}
 *     />
 *   );
 * }
 */
export declare function RateXAIChat(props: MountOptions): React.JSX.Element;

// ─── React Drawer (floating sidebar) ─────────────────────────────

/**
 * Floating chat drawer (à la Intercom).
 * Renders a FAB button; clicking it slides open a chat panel.
 *
 * Always uses compact mode internally — no need to set `compact`.
 *
 * For Vike SSR apps:
 *   import { clientOnly } from 'vike/clientOnly';
 *   const Drawer = clientOnly(() =>
 *     import('@ratexai/chat-widget').then(m => ({ default: m.RateXAIChatDrawer }))
 *   );
 *
 * @example
 * import { RateXAIChatDrawer } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 *
 * <RateXAIChatDrawer
 *   chainlitUrl="https://chat.ratexai.io"
 *   position="right"
 *   width="400px"
 *   onOpen={() => analytics.track('chat_opened')}
 * />
 */
export declare function RateXAIChatDrawer(
  props: DrawerOptions,
): React.JSX.Element;

// ─── Vanilla mount / unmount ──────────────────────────────────────

/**
 * Mount the chat widget into a DOM element.
 * Supports multiple instances on the same page.
 * Returns a cleanup function that unmounts this instance.
 *
 * Throws in SSR environments — use dynamic import or clientOnly().
 *
 * @example
 * import { mount } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 *
 * const destroy = mount('#chat', {
 *   chainlitUrl: 'https://api.example.com',
 *   onReady: () => console.log('ready'),
 * });
 *
 * // Later:
 * destroy();
 */
export declare function mount(
  selector: string | HTMLElement,
  options?: MountOptions,
): () => void;

/**
 * Unmount widget from a specific container.
 * Prefer the cleanup function returned by mount().
 * No-op in SSR environments.
 */
export declare function unmount(selector?: string | HTMLElement): void;

// ─── Web Component ────────────────────────────────────────────────

/**
 * The <ratexai-chat> custom element class.
 *
 * Attributes:
 *   server-url — Chainlit backend URL
 *   height     — CSS height value (default "600px")
 *
 * Events:
 *   ratexai:ready    — Widget mounted
 *   ratexai:error    — CustomEvent<Error>
 *   ratexai:execute  — CustomEvent<Record<string, string>>
 *   ratexai:navigate — CustomEvent<Record<string, string>>
 *
 * Height changes update the container style without re-mounting.
 * server-url changes trigger a full re-mount (new connection).
 */
export declare class RateXAIChatElement extends HTMLElement {
  static readonly observedAttributes: string[];
  connectedCallback(): void;
  disconnectedCallback(): void;
  attributeChangedCallback(
    name: string,
    oldValue: string | null,
    newValue: string | null,
  ): void;
}

/**
 * Register the <ratexai-chat> custom element.
 * Safe to call multiple times.
 * No-op in SSR environments (no `customElements` API).
 *
 * @example
 * import { register } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 * register();
 * // <ratexai-chat server-url="https://..."></ratexai-chat>
 *
 * @param tagName — Custom element tag name (default "ratexai-chat")
 */
export declare function register(tagName?: string): void;
