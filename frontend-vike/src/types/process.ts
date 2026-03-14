/**
 * Process flow types — V2 runtime-driven process state.
 *
 * These types map directly to the backend ``process_step`` events.
 * The frontend is a pure renderer — no independent derivation of labels,
 * steps, or completion summaries.
 */

// ---------------------------------------------------------------------------
// Step payload
// ---------------------------------------------------------------------------

export interface ProcessStepPayload {
  /** Internal step identifier (e.g. "market_mood", "whale_tracker") */
  id: string;
  /** User-facing label (e.g. "Analyzing Market Pulse", "Market Pulse") */
  label: string;
  /** Step status */
  status: "active" | "completed" | "skipped";
  /** Agent name if this step is run by a specific agent */
  agentName?: string;
  /** Widget type produced by this step, if any */
  widgetType?: string;
}

// ---------------------------------------------------------------------------
// Process step event (from backend)
// ---------------------------------------------------------------------------

export interface ProcessStepEvent {
  event: "process_step";
  requestId: string;
  requestKind: string;
  assetSymbol: string;
  /** Currently active step (null if all steps completed) */
  step: ProcessStepPayload | null;
  /** All completed steps in order */
  completedSteps: ProcessStepPayload[];
  /** Agent names currently active (e.g. ["Trend Agent", "Whale Agent"]) */
  agentsActive: string[];
  /** Task header line (e.g. "Building Dashboard for BTC") */
  taskHeader: string;
  /** Overall flow status */
  overallStatus: "active" | "done" | "failed" | "stopped";
  /** Summary line shown on completion */
  completionSummary?: string;
}

// ---------------------------------------------------------------------------
// Aggregated flow state (derived in useProcessFlow)
// ---------------------------------------------------------------------------

export interface ProcessFlowState {
  /** Request ID this flow belongs to */
  requestId: string;
  /** Request kind (e.g. "dashboard", "analyze") */
  requestKind: string;
  /** Asset symbol (e.g. "BTC") */
  assetSymbol: string;
  /** Task header line */
  taskHeader: string;
  /** Currently active step */
  activeStep: ProcessStepPayload | null;
  /** Completed steps in order */
  completedSteps: ProcessStepPayload[];
  /** Currently active agent names */
  agentsActive: string[];
  /** Overall status */
  overallStatus: "active" | "done" | "failed" | "stopped";
  /** Completion summary */
  completionSummary: string | null;
  /** Noun-form completion header (e.g. "Market Mood for BTC") */
  completionHeader: string | null;
  /** Anchor message ID (user message this flow is attached to) */
  anchorMessageId: string | null;
}
