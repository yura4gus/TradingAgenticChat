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

// Phase 6: Re-export from runtime types (canonical location)
export type { SetupItem as SetupStateItem } from "./runtime";

// Phase 6: PipelineSummaryState re-exported from runtime types
export type { PipelineSummaryEvent as PipelineSummaryState } from "./runtime";

export interface HotCommand {
  id: string;
  label: string;
  value: string;
  costHint?: string;
}

// Phase 6: Re-export from runtime types (canonical location)
export type { BillingLedgerItem } from "./runtime";

export interface FlatMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
  assetSymbol?: string;
  chatId?: string;
  streaming?: boolean;
  widgetHtml?: string;
}
