import React, { useRef, useEffect, useMemo } from "react";
import DOMPurify from "dompurify";
import { uuid } from "@/lib/uuid";
import { useWidgetAction, type ActionHandler } from "@/hooks/useWidgetAction";
import { useChatInteract } from "@chainlit/react-client";

interface WidgetRendererProps {
  /** Raw HTML string from Python widget renderer */
  html: string;
  /** Optional custom action handler override */
  onAction?: ActionHandler;
  /** Additional CSS class names */
  className?: string;
}

/**
 * WidgetRenderer — renders server-generated HTML widgets in the React tree.
 *
 * The Python backend produces self-contained HTML strings with BEM-style
 * CSS (rx-card, rx-section, etc.). This component:
 *
 *   1. Safely injects the HTML via dangerouslySetInnerHTML
 *   2. Attaches click handlers for data-action buttons
 *   3. Wires "callback" actions to send messages back to the agent
 *   4. Handles section collapse/expand interactivity
 */
export function WidgetRenderer({ html, onAction, className = "" }: WidgetRendererProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { sendMessage } = useChatInteract();

  useWidgetAction({
    containerRef: containerRef as React.RefObject<HTMLElement>,
    onAction,
    onCallback: (event) => {
      // "callback" actions send a message back to the Chainlit agent
      const text = event.payload.message;
      if (!text) return;
      sendMessage(
        {
          id: uuid(),
          name: "User",
          type: "user_message" as const,
          output: text,
          createdAt: new Date().toISOString(),
        },
        [],
      );
    },
    onExecute: (event) => {
      // "execute" actions — dispatch on container with bubbles so embed.tsx can catch it
      const target = containerRef.current ?? window;
      target.dispatchEvent(
        new CustomEvent("ratexai:execute", { detail: event.payload, bubbles: true }),
      );
    },
    onNavigate: (event) => {
      // "navigate" actions — dispatch on container with bubbles for host app routing
      const target = containerRef.current ?? window;
      target.dispatchEvent(
        new CustomEvent("ratexai:navigate", { detail: event.payload, bubbles: true }),
      );
    },
    onExternal: (event) => {
      const url = event.payload.url;
      if (url) window.open(url, "_blank", "noopener,noreferrer");
    },
    onToggle: (event) => {
      const target = event.payload.target;
      if (!target || !containerRef.current) return;
      const el = containerRef.current.querySelector(
        `[data-toggle-id="${target}"]`,
      );
      if (el instanceof HTMLElement) {
        el.style.display = el.style.display === "none" ? "" : "none";
      }
    },
  });

  // Handle section collapse/expand
  useEffect(() => {
    if (!containerRef.current) return;
    const collapsibles = containerRef.current.querySelectorAll(
      ".rx-section--collapsible .rx-section__title",
    );
    const handleToggle = (e: Event) => {
      const section = (e.target as HTMLElement).closest(".rx-section");
      section?.classList.toggle("rx-section--collapsed");
    };
    collapsibles.forEach((el) => el.addEventListener("click", handleToggle));
    return () =>
      collapsibles.forEach((el) =>
        el.removeEventListener("click", handleToggle),
      );
  }, [html]);

  const sanitizedHtml = useMemo(
    () =>
      DOMPurify.sanitize(html, {
        ADD_TAGS: ["style"],
        ADD_ATTR: [
          "data-action",
          "data-asset",
          "data-confirm",
          "data-payload",
          "data-toggle-id",
          "data-message",
          "data-widget",
          "data-plan-id",
          "data-side",
          "data-view",
          "data-target",
          "data-position-id",
        ],
        FORCE_BODY: true,
      }),
    [html],
  );

  return (
    <div
      ref={containerRef}
      className={`rx-widget-container ${className}`.trim()}
      dangerouslySetInnerHTML={{ __html: sanitizedHtml }}
    />
  );
}
