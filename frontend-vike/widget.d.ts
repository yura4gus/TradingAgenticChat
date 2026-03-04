/**
 * @ratexai/chat-widget — TypeScript declarations.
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
  /** Fired once after the widget mounts and connects. */
  onReady?: () => void;
  /** Fired on unrecoverable error. */
  onError?: (error: Error) => void;
  /** Callback when a trade execution action fires. */
  onExecute?: (payload: Record<string, string>) => void;
  /** Callback when a navigation action fires. */
  onNavigate?: (payload: Record<string, string>) => void;
}

// ─── React Component ──────────────────────────────────────────────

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

// ─── Vanilla mount / unmount ──────────────────────────────────────

/**
 * Mount the chat widget into a DOM element.
 * Supports multiple instances on the same page.
 * Returns a cleanup function that unmounts this instance.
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
