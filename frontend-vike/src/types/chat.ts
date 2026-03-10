export interface SavedSession {
  id: string;
  asset: string;
  title: string;
  lastMessage: string;
  timestamp: string;
}

export interface SavedSnapshot {
  sessionId: string;
  asset: string;
  messages: any[];
  elements: any[];
  actions: any[];
  updatedAt: string;
}

export interface RequestTraceCard {
  requestId: string;
  anchorMessageId?: string;
  requestKind: string;
  status: string;
  progress: number;
  stages: string[];
  taskHeader: string;
  compactStatus: string;
  contextLine: string;
  expandedSteps?: string[];
  widgetAssemblyStates?: string[];
  finalCompletion?: string[];
  createdAt: string;
  updatedAt: string;
}

export interface StateEvent {
  event: string;
  createdAt: string;
  isHydration?: boolean;
  [key: string]: unknown;
}

export interface SetupStateItem {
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

export interface PipelineSummaryState {
  runId: string;
  scenario: string;
  assetSymbol: string;
  status: string;
  stageMetricsMs?: Record<string, number>;
  widgetCompleteness?: Record<string, number>;
  error?: string;
  updatedAt?: string;
}

export interface HotCommand {
  id: string;
  label: string;
  value: string;
  costHint?: string;
}

export interface BillingLedgerItem {
  created_at?: string;
  source?: string;
  command?: string;
  amount?: number;
  balance_after?: number;
  task_type?: string;
}

export interface FlatMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
  assetSymbol?: string;
  streaming?: boolean;
  widgetHtml?: string;
}
