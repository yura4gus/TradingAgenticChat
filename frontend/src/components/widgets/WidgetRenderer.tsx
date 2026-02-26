/**
 * WidgetRenderer — renders server-generated HTML widgets in the React tree.
 *
 * The Python backend produces self-contained HTML strings with BEM CSS classes.
 * This component safely renders them inside the chat message area and
 * attaches the action event handler.
 *
 * For teams building native React widgets, this component can be replaced
 * with direct React component rendering. The HTML approach is the default
 * to keep the library embeddable without a custom frontend build.
 *
 * Usage:
 *   <WidgetRenderer html={widgetHtml} onAction={handleAction} />
 */

import React, { useRef, useEffect } from "react";
import { useWidgetAction, type ActionHandler } from "@/hooks/useWidgetAction";

interface WidgetRendererProps {
  /** Raw HTML string from Python widget renderer */
  html: string;
  /** Optional action handler for interactive elements */
  onAction?: ActionHandler;
  /** Optional navigate handler */
  onNavigate?: ActionHandler;
  /** Optional execute handler */
  onExecute?: ActionHandler;
  /** Optional callback handler (sends message to agent) */
  onCallback?: ActionHandler;
  /** Additional CSS class names */
  className?: string;
}

export const WidgetRenderer: React.FC<WidgetRendererProps> = ({
  html,
  onAction,
  onNavigate,
  onExecute,
  onCallback,
  className = "",
}) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useWidgetAction({
    containerRef: containerRef as React.RefObject<HTMLElement>,
    onAction,
    onNavigate,
    onExecute,
    onCallback,
    onToggle: (event) => {
      // Default toggle behavior: show/hide target element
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

  return (
    <div
      ref={containerRef}
      className={`rx-widget-container ${className}`.trim()}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
};
