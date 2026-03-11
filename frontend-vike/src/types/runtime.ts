/**
 * Runtime state contracts — typed frontend equivalents of backend state events.
 *
 * Phase 6: Single source of truth for all state flowing from backend to frontend.
 * Maps 1:1 to backend ``runtime.contracts.EventType`` payloads.
 *
 * Every ``__RX_STATE__:`` payload from the backend is parsed into one of these
 * typed interfaces, replacing the untyped ``StateEvent`` bag.
 */

// ---------------------------------------------------------------------------
// Event discriminator
// ---------------------------------------------------------------------------

export type RuntimeEventType =
  | "request_state"
  | "process_state"
  | "process_step"
  | "flow_state"
  | "setup_state"
  | "pipeline_run_summary"
  | "credits_state"
  | "asset_state"
  | "profile_state"
  | "llm_state"
  | "billing_ledger_state";

// ---------------------------------------------------------------------------
// Per-event payload types
// ---------------------------------------------------------------------------

export interface ProcessStateEvent {
  event: "process_state";
  requestId: string;
  requestKind: string;
  status: "in_progress" | "done" | "stopped" | "failed";
  progress: number;
  assetSymbol: string;
  stage: string;
  mode: string;
  taskHeader: string;
  compactStatus: string;
  contextLine: string;
  expandedSteps?: string[];
  widgetAssemblyStates?: string[];
  finalCompletion?: string[];
  createdAt: string;
}

export interface RequestStateEvent {
  event: "request_state";
  requestId: string;
  requestKind: string;
  stage: string;
  status: string;
  progress: number;
  assetSymbol: string;
  createdAt: string;
  updatedAt: string;
}

export interface FlowStateEvent {
  event: "flow_state";
  flow: string;
  status: string;
  assetSymbol: string;
  context: string;
  updatedAt: string;
}

export interface SetupStateEvent {
  event: "setup_state";
  assetSymbol: string;
  setups: SetupItem[];
}

export interface SetupItem {
  planId: string;
  asset: string;
  status: "draft" | "active" | "confirmed" | "cancelled" | "executed" | "expired";
  side?: string;
  timeframe?: string;
  entry?: number;
  target?: number;
  stop?: number;
  riskPct?: number;
  expectedRr?: number;
  executionStatus?: string;
  confirmed?: boolean;
  executed?: boolean;
  positionId?: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface PipelineSummaryEvent {
  event: "pipeline_run_summary";
  runId: string;
  scenario: string;
  assetSymbol: string;
  status: string;
  stageMetricsMs?: Record<string, number>;
  widgetCompleteness?: Record<string, number>;
  widgetSources?: Record<string, string>;
  error?: string;
  updatedAt?: string;
}

export interface CreditsStateEvent {
  event: "credits_state";
  balance: number;
  dailyLimit: number;
  status: string;
  tier: string;
  commandCosts?: Record<string, number>;
}

export interface AssetStateEvent {
  event: "asset_state";
  symbol: string;
  pair: string;
  name: string;
}

export interface ProfileStateEvent {
  event: "profile_state";
  style: string;
  riskProfile: string;
  goals?: string[];
  subscriptionTier: string;
}

export interface LlmStateEvent {
  event: "llm_state";
  provider: string;
  model: string;
  available: string[];
  hint: string;
}

export interface BillingLedgerStateEvent {
  event: "billing_ledger_state";
  items: BillingLedgerItem[];
}

export interface BillingLedgerItem {
  created_at?: string;
  source?: string;
  command?: string;
  amount?: number;
  balance_after?: number;
  task_type?: string;
}

// ---------------------------------------------------------------------------
// Union type for all runtime events
// ---------------------------------------------------------------------------

export type RuntimeEvent =
  | ProcessStateEvent
  | RequestStateEvent
  | FlowStateEvent
  | SetupStateEvent
  | PipelineSummaryEvent
  | CreditsStateEvent
  | AssetStateEvent
  | ProfileStateEvent
  | LlmStateEvent
  | BillingLedgerStateEvent;

// ---------------------------------------------------------------------------
// Aggregated runtime state (single source of truth for frontend)
// ---------------------------------------------------------------------------

export interface RuntimeState {
  /** Active coin symbol (e.g. "BTC", "ETH") */
  activeCoin: string;

  /** Current request being processed */
  activeRequest: ProcessStateEvent | null;

  /** All process state traces indexed by requestId */
  processTraces: Map<string, ProcessStateEvent>;

  /** Current flow state */
  flowState: FlowStateEvent | null;

  /** Active trade setups */
  setupState: SetupStateEvent | null;

  /** Latest pipeline summary */
  pipelineSummary: PipelineSummaryEvent | null;

  /** Credit balance and costs */
  creditsState: CreditsStateEvent | null;

  /** Server-side asset context */
  assetState: AssetStateEvent | null;

  /** User profile metadata */
  profileState: ProfileStateEvent | null;

  /** LLM provider info */
  llmState: LlmStateEvent | null;

  /** Billing ledger */
  billingLedger: BillingLedgerItem[];
}

// ---------------------------------------------------------------------------
// Default state factory
// ---------------------------------------------------------------------------

export function createDefaultRuntimeState(): RuntimeState {
  return {
    activeCoin: "",
    activeRequest: null,
    processTraces: new Map(),
    flowState: null,
    setupState: null,
    pipelineSummary: null,
    creditsState: null,
    assetState: null,
    profileState: null,
    llmState: null,
    billingLedger: [],
  };
}
