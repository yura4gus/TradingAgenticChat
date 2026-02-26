/**
 * RateXAI Trading Chat — Custom Chainlit Frontend Entry Point
 *
 * This module extends the Chainlit React client with custom widget
 * rendering capabilities. It provides:
 *
 * 1. Widget component registry — maps widget types to React components
 * 2. Theme provider — CSS custom properties from design tokens
 * 3. Action handler — intercepts widget button clicks
 * 4. Chat message renderer — renders HTML widgets inside chat messages
 */

export { WidgetRenderer } from "@/components/widgets/WidgetRenderer";
export { ThemeProvider } from "@/theme/ThemeProvider";
export { useWidgetAction } from "@/hooks/useWidgetAction";
export type * from "@/types/widgets";
export type * from "@/types/actions";
