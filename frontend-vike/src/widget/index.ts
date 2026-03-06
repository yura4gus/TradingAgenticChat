/**
 * @ratexai/chat-widget — Main entry point.
 *
 * Four integration modes:
 *
 * 1. React component (full-page):
 *    import { RateXAIChat } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    <RateXAIChat chainlitUrl="https://api.example.com" />
 *
 * 2. React drawer (floating sidebar, à la Intercom):
 *    import { RateXAIChatDrawer } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    <RateXAIChatDrawer chainlitUrl="https://..." position="right" />
 *
 * 3. Vanilla JS (mount/unmount):
 *    import { mount } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    const destroy = mount('#chat', { chainlitUrl: 'https://...' });
 *
 * 4. Web Component:
 *    import { register } from '@ratexai/chat-widget';
 *    import '@ratexai/chat-widget/style.css';
 *    register();
 *    // then in HTML: <ratexai-chat server-url="https://..."></ratexai-chat>
 *
 * SSR safety (Vike / Next.js):
 *    import { clientOnly } from 'vike/clientOnly';
 *    const Drawer = clientOnly(() =>
 *      import('@ratexai/chat-widget').then(m => ({ default: m.RateXAIChatDrawer }))
 *    );
 */

// ─── React component (full-page) ─────────────────────────────────
export { RateXAIChatWidget as RateXAIChat } from "../lib/embed";

// ─── React drawer (floating sidebar) ─────────────────────────────
export { RateXAIChatDrawer } from "./drawer";

// ─── Vanilla mount / unmount ──────────────────────────────────────
export { mount, unmount } from "../lib/embed";

// ─── Web Component ────────────────────────────────────────────────
export { RateXAIChatElement, register } from "./web-component";

// ─── Types ────────────────────────────────────────────────────────
export type { MountOptions } from "../lib/embed";
export type { DrawerOptions } from "./drawer";
