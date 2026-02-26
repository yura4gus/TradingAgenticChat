/**
 * Action type definitions for widget interactivity.
 *
 * These types mirror the Python action system in widgets/html/actions.py.
 */

export type ActionType =
  | "navigate"
  | "execute"
  | "toggle"
  | "callback"
  | "external";

export type ActionVariant =
  | "primary"
  | "secondary"
  | "danger"
  | "ghost"
  | "success";

export interface WidgetAction {
  label: string;
  actionType: ActionType;
  payload: Record<string, string>;
  variant: ActionVariant;
  icon?: string;
  disabled?: boolean;
  confirm?: boolean;
}

/**
 * Maps action types to their expected payloads.
 *
 * navigate:  { asset, view }
 * execute:   { planId }
 * toggle:    { target }
 * callback:  { message }
 * external:  { url }
 */
export interface ActionPayloads {
  navigate: { asset: string; view: string };
  execute: { "plan-id": string };
  toggle: { target: string };
  callback: { message: string };
  external: { url: string };
}
