/**
 * <ratexai-chat> Web Component.
 *
 * Usage (after calling register()):
 *   <ratexai-chat
 *     server-url="https://api.example.com"
 *     height="600px"
 *     class="my-custom-class"
 *   ></ratexai-chat>
 *
 * Attributes:
 *   server-url  — Chainlit backend URL (defaults to current origin)
 *   height      — Container height CSS value (default "600px")
 *
 * Events emitted:
 *   ratexai:ready    — Widget mounted and connected
 *   ratexai:error    — Unrecoverable error (detail: Error)
 *   ratexai:execute  — Trade execution payload
 *   ratexai:navigate — Navigation payload
 *
 * NOTE: This component does NOT use Shadow DOM because:
 *   1. React synthetic events don't cross shadow boundaries reliably
 *   2. Recoil requires the React root in the main document tree
 *   3. External fonts (@import) don't load inside shadow roots
 *   All styles use the `rx-` prefix for namespace isolation.
 */

import React from "react";
import ReactDOM from "react-dom/client";
import { RateXAIChatWidget } from "../lib/embed";

export class RateXAIChatElement extends HTMLElement {
  private _root: ReactDOM.Root | null = null;
  private _container: HTMLDivElement | null = null;

  static get observedAttributes() {
    return ["server-url", "height"];
  }

  connectedCallback() {
    this._mountWidget();
  }

  disconnectedCallback() {
    this._root?.unmount();
    this._root = null;
    if (this._container) {
      this._container.remove();
      this._container = null;
    }
  }

  attributeChangedCallback(
    name: string,
    oldValue: string | null,
    newValue: string | null,
  ) {
    if (oldValue === newValue) return;

    // Height change: update container style without remounting
    if (name === "height" && this._container) {
      this._container.style.height = newValue || "600px";
      return;
    }

    // server-url change: full remount needed (new API client)
    if (this._root) {
      this._root.unmount();
      this._root = null;
      if (this._container) {
        this._container.remove();
        this._container = null;
      }
      this._mountWidget();
    }
  }

  private _mountWidget() {
    this._container = document.createElement("div");
    this._container.style.height = this.getAttribute("height") || "600px";
    this._container.style.width = "100%";
    this.appendChild(this._container);

    const dispatch = (name: string, detail?: unknown) => {
      this.dispatchEvent(
        new CustomEvent(name, { detail, bubbles: false, composed: true }),
      );
    };

    this._root = ReactDOM.createRoot(this._container);
    this._root.render(
      React.createElement(RateXAIChatWidget, {
        chainlitUrl: this.getAttribute("server-url") || undefined,
        height: "100%",
        onReady: () => dispatch("ratexai:ready"),
        onError: (err: Error) => dispatch("ratexai:error", err),
        onExecute: (payload: Record<string, string>) =>
          dispatch("ratexai:execute", payload),
        onNavigate: (payload: Record<string, string>) =>
          dispatch("ratexai:navigate", payload),
      }),
    );
  }
}

/**
 * Register the <ratexai-chat> custom element.
 * Safe to call multiple times — only registers once.
 *
 * @param tagName - Custom element tag (default "ratexai-chat")
 */
export function register(tagName = "ratexai-chat"): void {
  if (typeof customElements === "undefined") return;
  if (!customElements.get(tagName)) {
    customElements.define(tagName, RateXAIChatElement);
  }
}
