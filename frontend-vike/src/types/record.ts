/**
 * Request record types — Process UX V2.
 *
 * Maps to backend ``chat/request_record.py`` event payloads.
 */

// ---------------------------------------------------------------------------
// Source record
// ---------------------------------------------------------------------------

export interface SourceRecordPayload {
  provider: string;
  sourceType: string;
  freshness: string;
  callsCount: number;
  tokensUsed: number;
  latencyMs: number;
  url?: string; // #5: optional clickable source URL
}

// ---------------------------------------------------------------------------
// Cost breakdown
// ---------------------------------------------------------------------------

export interface CostBreakdownPayload {
  totalCredits: number;
  baseCost: number;
  llmCost: number;
  dataCost: number;
  agentCost: number;
  stepsCount: number;
  agentsCount: number;
  providersCount: number;
  totalTokens: number;
  summary: string;
}

// ---------------------------------------------------------------------------
// Step record
// ---------------------------------------------------------------------------

export interface StepRecordPayload {
  id: string;
  label: string;
  status: string;
  agentName?: string;
  widgetType?: string;
  durationMs?: number;
}

// ---------------------------------------------------------------------------
// Request record
// ---------------------------------------------------------------------------

export interface RequestRecordPayload {
  event: "request_record";
  requestId: string;
  requestKind: string;
  assetSymbol: string;
  taskHeader: string;
  steps: StepRecordPayload[];
  agentsUsed: string[];
  status: string;
  sources: SourceRecordPayload[];
  dataMode: string;
  widgetsBuilt: string[];
  widgetCompleteness: Record<string, number>;
  creditsCharged: number;
  costBreakdown: CostBreakdownPayload;
  startedAt: string;
  completedAt: string;
  durationMs: number;
  stageDurationsMs: Record<string, number>;
  completionSummary: string;
  finalOutcome: string;
}
