/**
 * useWidgetAction — hook for handling widget action button clicks.
 *
 * Intercepts clicks on elements with data-action attributes and
 * dispatches them to the appropriate handler.
 *
 * Action types:
 *   - navigate:  Open asset tab / view change
 *   - execute:   Send trade to financial layer (with confirmation)
 *   - toggle:    Expand/collapse widget sections
 *   - callback:  Send message back to the chat agent
 *   - external:  Open external URL
 */

import { useEffect, useCallback, useRef } from "react";

export type ActionType =
  | "navigate"
  | "execute"
  | "toggle"
  | "callback"
  | "external";

export interface WidgetActionEvent {
  type: ActionType;
  payload: Record<string, string>;
  element: HTMLElement;
}

export type ActionHandler = (event: WidgetActionEvent) => void;

interface UseWidgetActionOptions {
  /** Container element ref — defaults to document.body */
  containerRef?: React.RefObject<HTMLElement>;
  /** Handlers for each action type */
  onNavigate?: ActionHandler;
  onExecute?: ActionHandler;
  onToggle?: ActionHandler;
  onCallback?: ActionHandler;
  onExternal?: ActionHandler;
  /** Catch-all handler */
  onAction?: ActionHandler;
}

export function useWidgetAction(options: UseWidgetActionOptions = {}) {
  const handlersRef = useRef(options);
  handlersRef.current = options;

  const handleClick = useCallback((e: MouseEvent) => {
    const target = (e.target as HTMLElement).closest<HTMLElement>(
      "[data-action]",
    );
    if (!target) return;

    const actionType = target.dataset.action as ActionType;
    if (!actionType) return;

    // Check for disabled state
    if (target.hasAttribute("disabled")) return;

    // Check for confirmation — mark the element as pending and dispatch
    // a confirmation event so the host app can show a proper dialog.
    // Falls back to window.confirm only as a last resort.
    if (target.dataset.confirm === "true") {
      const confirmEvent = new CustomEvent("ratexai:confirm-request", {
        detail: { element: target, actionType },
        bubbles: true,
        cancelable: true,
      });
      const handled = !target.dispatchEvent(confirmEvent);
      if (!handled) {
        // No listener prevented the event — fall back to native confirm
        const confirmed = window.confirm("Are you sure you want to proceed?");
        if (!confirmed) return;
      }
    }

    // Extract all data-* attributes as payload
    const payload: Record<string, string> = {};
    for (const [key, value] of Object.entries(target.dataset)) {
      if (key !== "action" && key !== "confirm" && value !== undefined) {
        payload[key] = value;
      }
    }

    const event: WidgetActionEvent = {
      type: actionType,
      payload,
      element: target,
    };

    // Dispatch to type-specific handler
    const handlers = handlersRef.current;
    switch (actionType) {
      case "navigate":
        handlers.onNavigate?.(event);
        break;
      case "execute":
        handlers.onExecute?.(event);
        break;
      case "toggle":
        handlers.onToggle?.(event);
        break;
      case "callback":
        handlers.onCallback?.(event);
        break;
      case "external":
        handlers.onExternal?.(event);
        break;
    }

    // Always fire catch-all
    handlers.onAction?.(event);
  }, []);

  // FE-5: Track the actual container element to ensure cleanup targets the right node
  const activeContainerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    // Clean up previous listener if container changed
    if (activeContainerRef.current) {
      activeContainerRef.current.removeEventListener("click", handleClick);
    }
    const container =
      handlersRef.current.containerRef?.current ?? document.body;
    activeContainerRef.current = container;
    container.addEventListener("click", handleClick);
    return () => {
      container.removeEventListener("click", handleClick);
      activeContainerRef.current = null;
    };
  }, [handleClick]);
}
