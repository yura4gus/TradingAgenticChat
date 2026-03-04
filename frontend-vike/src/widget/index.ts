/**
 * @ratexai/chat-widget — Main entry point.
 *
 * Three integration modes:
 *
 * 1. React component:
 *    import { RateXAIChat } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    <RateXAIChat serverUrl="https://api.example.com" />
 *
 * 2. Vanilla JS (mount/unmount):
 *    import { mount } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    const destroy = mount('#chat', { chainlitUrl: 'https://...' });
 *
 * 3. Web Component:
 *    import { register } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    register();
 *    // then in HTML: <ratexai-chat server-url="https://..."></ratexai-chat>
 */

// ─── React component ──────────────────────────────────────────────
export { RateXAIChatWidget as RateXAIChat } from "../lib/embed";

// ─── Vanilla mount / unmount ──────────────────────────────────────
export { mount, unmount } from "../lib/embed";

// ─── Web Component ────────────────────────────────────────────────
export { RateXAIChatElement, register } from "./web-component";

// ─── Types ────────────────────────────────────────────────────────
export type { MountOptions } from "../lib/embed";
