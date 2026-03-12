/**
 * Sentry initialization for the frontend.
 *
 * Reads VITE_SENTRY_DSN from environment (set in .env or at build time).
 * If not set, Sentry is silently disabled.
 *
 * Usage (call once at app startup, e.g. in main.tsx):
 *   import { initSentry } from "@/lib/sentry";
 *   initSentry();
 */

import * as Sentry from "@sentry/react";

let _initialized = false;

export function initSentry(): boolean {
  if (_initialized) return true;

  const dsn = import.meta.env.VITE_SENTRY_DSN || "";
  if (!dsn) {
    console.log("[Sentry] VITE_SENTRY_DSN not set — disabled");
    return false;
  }

  try {
    Sentry.init({
      dsn,
      environment: import.meta.env.VITE_SENTRY_ENVIRONMENT || "development",
      release: import.meta.env.VITE_SENTRY_RELEASE || "ratexai-chat-ui@0.1.0",
      integrations: [
        Sentry.browserTracingIntegration(),
        Sentry.replayIntegration({ maskAllText: false, blockAllMedia: false }),
      ],
      tracesSampleRate: parseFloat(import.meta.env.VITE_SENTRY_TRACES_SAMPLE_RATE || "0.2"),
      replaysSessionSampleRate: 0.1,
      replaysOnErrorSampleRate: 1.0,
    });
    _initialized = true;
    console.log("[Sentry] Initialized");
    return true;
  } catch (e) {
    console.warn("[Sentry] Init failed:", e);
    return false;
  }
}

export { Sentry };
