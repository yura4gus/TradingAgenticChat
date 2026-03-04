/**
 * <ratexai-chat> Web Component.
 *
 * Usage (after calling register()):
 *   <ratexai-chat
 *     server-url="https://api.example.com"
 *     height="600px"
 *   ></ratexai-chat>
 *
 * Attributes:
 *   server-url  — Chainlit backend URL (defaults to current origin)
 *   height      — Container height CSS value (default "600px")
 *
 * Events emitted:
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
import type { MountOptions } from "../lib/embed";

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
    _name: string,
    oldValue: string | null,
    newValue: string | null,
  ) {
    if (oldValue === newValue) return;
    // Re-mount with new attributes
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

  private _getOptions(): MountOptions {
    return {
      chainlitUrl: this.getAttribute("server-url") || undefined,
      height: this.getAttribute("height") || "600px",
      onExecute: (payload) => {
        this.dispatchEvent(
          new CustomEvent("ratexai:execute", { detail: payload, bubbles: true }),
        );
      },
      onNavigate: (payload) => {
        this.dispatchEvent(
          new CustomEvent("ratexai:navigate", { detail: payload, bubbles: true }),
        );
      },
    };
  }

  private _mountWidget() {
    this._container = document.createElement("div");
    this._container.className = "rx-app";
    this._container.style.height = this.getAttribute("height") || "600px";
    this._container.style.width = "100%";
    this.appendChild(this._container);

    const opts = this._getOptions();
    this._root = ReactDOM.createRoot(this._container);
    this._root.render(
      React.createElement(RateXAIChatWidget, { ...opts, height: "100%" }),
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
