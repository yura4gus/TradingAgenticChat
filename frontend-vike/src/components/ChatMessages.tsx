import React from "react";
import { ErrorBoundary } from "./ErrorBoundary";
import { MessageBubble } from "./MessageBubble";
import { WelcomeScreen } from "./WelcomeScreen";
import { ProcessFlowCard } from "./ProcessFlowCard";
import { RequestRecordCard } from "./RequestRecordCard";
import { RequestTraceCardView } from "./RequestTraceCard";
import { DEFAULT_ASSET } from "@/lib/constants";
import type { IAction, IMessageElement } from "@/lib/chat-client";
import type { FlatMessage } from "@/types/chat";
import type { RequestRecordPayload } from "@/types/record";

interface ChatMessagesProps {
  visibleMessages: FlatMessage[];
  elements: IMessageElement[];
  connected: boolean;
  hasStarted: boolean;
  activeToken: string | undefined;
  processFlow: any;
  requestRecords: Map<string, any>;
  /** Persistent completed records anchored to user messages by ID */
  anchoredRecords: Map<string, RequestRecordPayload[]>;
  traces: {
    activeRequestTrace: any;
    activeTraceAnchorMessageId: string | null;
    expandedTraceIds: Set<string>;
    setExpandedTraceIds: React.Dispatch<React.SetStateAction<Set<string>>>;
  };
  askUser: any;
  askActionButtons: IAction[];
  messagesEndRef: React.RefObject<HTMLDivElement>;
  onMessageAction: (action: IAction) => void;
  onAskAction: (action: IAction) => void;
  onSend: (content: string) => void;
  onAction: (value: string) => void;
  onTraceToggle: (requestId: string, expand: boolean) => void;
  onRestartTrace: (trace: { requestKind: string }) => void;
}

export function ChatMessages({
  visibleMessages,
  elements,
  connected,
  hasStarted,
  activeToken,
  processFlow,
  requestRecords,
  anchoredRecords,
  traces,
  askUser,
  askActionButtons,
  messagesEndRef,
  onMessageAction,
  onAskAction,
  onSend,
  onAction,
  onTraceToggle,
  onRestartTrace,
}: ChatMessagesProps) {
  // The requestId currently owned by the active processFlow (if any).
  // We skip rendering a persistent record for this ID to avoid duplicates.
  const activeFlowRequestId = processFlow?.requestId || "";

  return (
    <main className={hasStarted ? "rx-chat__messages rx-chat__messages--started" : "rx-chat__messages"}>
      {visibleMessages.length === 0 && connected && (
        <WelcomeScreen onSuggestion={onSend} onAction={onAction} activeToken={activeToken || DEFAULT_ASSET} />
      )}
      {visibleMessages.length === 0 && !connected && (
        <div className="rx-chat__thinking">
          <span className="rx-chat__thinking-icon" />
          <span className="rx-chat__thinking-text">Connecting...</span>
        </div>
      )}

      {visibleMessages.map((msg) => (
        <React.Fragment key={`msg-${msg.id}`}>
          <ErrorBoundary>
            <MessageBubble message={msg} elements={elements} onActionClick={onMessageAction} />
          </ErrorBoundary>

          {/* V2: Live ProcessFlowCard anchored to user message (active state) */}
          {processFlow && processFlow.overallStatus === "active" && processFlow.anchorMessageId === msg.id && (
            <ErrorBoundary>
              <ProcessFlowCard flow={processFlow} position="inline" />
            </ErrorBoundary>
          )}

          {/* V2: Persistent RequestRecordCards — survive after processFlow completes */}
          {anchoredRecords.has(msg.id) && anchoredRecords.get(msg.id)!.map((record) => (
            // Skip if processFlow is actively showing this request (avoid duplicate)
            record.requestId !== activeFlowRequestId || processFlow?.overallStatus !== "active" ? (
              <ErrorBoundary key={`record-${record.requestId}`}>
                <RequestRecordCard record={record} />
              </ErrorBoundary>
            ) : null
          ))}

          {/* Legacy: RequestTraceCard (used when no V2 events exist) */}
          {!processFlow && traces.activeRequestTrace && traces.activeTraceAnchorMessageId === msg.id ? (
            <div className="rx-trace-anchor">
              <RequestTraceCardView
                trace={traces.activeRequestTrace}
                isExpanded={traces.expandedTraceIds.has(traces.activeRequestTrace.requestId)}
                onToggleExpand={onTraceToggle}
                onRestart={onRestartTrace}
              />
            </div>
          ) : null}
        </React.Fragment>
      ))}

      {/* V2: Bottom flow card when no inline anchor matched (active only) */}
      {processFlow && processFlow.overallStatus === "active" && !processFlow.anchorMessageId && (
        <ErrorBoundary><ProcessFlowCard flow={processFlow} position="bottom" /></ErrorBoundary>
      )}

      {/* Legacy: Bottom trace card when no V2 events */}
      {!processFlow && traces.activeRequestTrace && !traces.activeTraceAnchorMessageId && (
        <RequestTraceCardView
          trace={traces.activeRequestTrace}
          isExpanded={traces.expandedTraceIds.has(traces.activeRequestTrace.requestId)}
          onToggleExpand={onTraceToggle}
          onRestart={onRestartTrace}
        />
      )}

      {askUser && askUser.spec.type === "action" && askActionButtons.length > 0 && (
        <div className="rx-chat__actions">
          {askActionButtons.map((action) => (
            <button key={action.id} className="rx-chat__action-btn" title={action.tooltip} onClick={() => onAskAction(action)}>
              {action.label}
            </button>
          ))}
        </div>
      )}

      <div ref={messagesEndRef} />
    </main>
  );
}
