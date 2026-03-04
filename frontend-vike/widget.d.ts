/**
 * @ratexai/chat-widget — TypeScript declarations.
 */

import React from "react";

// ─── Options ──────────────────────────────────────────────────────

export interface MountOptions {
  /** Chainlit backend URL (defaults to current origin). */
  chainlitUrl?: string;
  /** CSS custom property overrides (e.g. { '--rx-color-primary': '#ff6600' }). */
  theme?: Record<string, string>;
  /** Container height (default "600px"). */
  height?: string;
  /** Callback when a trade execution action fires. */
  onExecute?: (payload: Record<string, string>) => void;
  /** Callback when a navigation action fires. */
  onNavigate?: (payload: Record<string, string>) => void;
}

// ─── React Component ──────────────────────────────────────────────

/**
 * Self-contained React chat widget.
 * Wraps ChatView with its own RecoilRoot + ChainlitContext.
 *
 * @example
 * import { RateXAIChat } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 *
 * function App() {
 *   return <RateXAIChat chainlitUrl="https://api.example.com" />;
 * }
 */
export declare function RateXAIChat(props: MountOptions): React.JSX.Element;

// ─── Vanilla mount / unmount ──────────────────────────────────────

/**
 * Mount the chat widget into a DOM element.
 * Returns a cleanup function.
 *
 * @example
 * import { mount } from '@ratexai/chat-widget';
 * import '@ratexai/chat-widget/style.css';
 *
 * const destroy = mount('#chat', { chainlitUrl: 'https://...' });
 */
export declare function mount(
  selector: string | HTMLElement,
  options?: MountOptions,
): () => void;

/** Unmount the last mounted widget. */
export declare function unmount(): void;

// ─── Web Component ────────────────────────────────────────────────

/**
 * The <ratexai-chat> custom element class.
 *
 * Attributes:
 *   server-url — Chainlit backend URL
 *   height     — CSS height value (default "600px")
 *
 * Events:
 *   ratexai:execute  — CustomEvent<Record<string, string>>
 *   ratexai:navigate — CustomEvent<Record<string, string>>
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
 * // Now use: <ratexai-chat server-url="https://..."></ratexai-chat>
 *
 * @param tagName — Custom element tag name (default "ratexai-chat")
 */
export declare function register(tagName?: string): void;
