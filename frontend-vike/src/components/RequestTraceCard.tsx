import type { RequestTraceCard as RequestTraceCardType } from "@/types/chat";
import {
  requestKindTitle,
  widgetAssemblyStates,
  finalSummaryLines,
  renderStageLabel,
} from "@/lib/trace-helpers";

interface RequestTraceCardProps {
  trace: RequestTraceCardType;
  isExpanded: boolean;
  onToggleExpand: (requestId: string, expand: boolean) => void;
  onRestart: (trace: RequestTraceCardType) => void;
}

export function RequestTraceCardView({ trace, isExpanded, onToggleExpand, onRestart }: RequestTraceCardProps) {
  const title = trace.taskHeader || requestKindTitle(trace.requestKind);
  const allStages = Array.from(new Set(trace.stages.filter((s) => String(s).trim().length > 0)));
  const currentStage = trace.stages[trace.stages.length - 1] || allStages[0];
  const widgetStates =
    trace.widgetAssemblyStates && trace.widgetAssemblyStates.length > 0
      ? trace.widgetAssemblyStates
      : widgetAssemblyStates(trace.stages);
  const rawFinalSummary =
    trace.finalCompletion && trace.finalCompletion.length > 0
      ? trace.finalCompletion
      : finalSummaryLines(trace, widgetStates);
  const currentStageNormalized = String(currentStage || "").trim().toLowerCase();
  const finalSummary = Array.from(new Set(rawFinalSummary.map((v) => String(v).trim()).filter(Boolean))).filter(
    (line) => line.toLowerCase() !== currentStageNormalized,
  );
  const isDone = trace.status === "done";
  const visibleStages = isExpanded ? allStages : (isDone ? allStages.slice(-2) : allStages.slice(-3));
  const canToggleHistory = allStages.length > visibleStages.length;

  const compactThinkingLine = (() => {
    const stage = String(currentStage || "Processing").trim();
    if (/^(Thinking|Analyzing|Scanning|Collecting|Building|Preparing|Checking|Routing)\b/i.test(stage)) {
      return stage;
    }
    const verbs = ["Thinking", "Analyzing", "Scanning", "Collecting", "Building", "Preparing", "Checking", "Routing"];
    const idx = Math.abs((trace.requestId || "").length + trace.stages.length) % verbs.length;
    return `${verbs[idx]} ${stage.toLowerCase()}`;
  })();

  if (trace.status === "done") {
    return (
      <div
        key={`request-${trace.requestId}`}
        className="rx-request-trace rx-request-trace--done"
        role="status"
        aria-live="polite"
      >
        <div className="rx-request-trace__head">
          <span className="rx-request-trace__dot" />
          <span className="rx-request-trace__title">{currentStage || `${title} ready`}</span>
        </div>
      </div>
    );
  }

  return (
    <div
      key={`request-${trace.requestId}`}
      className={`rx-request-trace rx-request-trace--${trace.status}`}
      role="status"
      aria-live="polite"
    >
      <div className="rx-request-trace__head">
        <span className="rx-request-trace__dot" />
        <span className="rx-request-trace__title">{title}</span>
      </div>
      <div className="rx-request-trace__line">{renderStageLabel(trace.compactStatus || compactThinkingLine)}</div>
      <ul className="rx-request-trace__timeline">
        {visibleStages.map((step, idx) => {
          const isCurrent = idx === visibleStages.length - 1 && trace.status !== "done";
          return (
            <li key={`${trace.requestId}-${step}`} className={isCurrent ? "is-current" : "is-done"}>
              <span className="rx-request-trace__timeline-mark">{isCurrent ? "\u2192" : "\u2713"}</span>
              <span>{step}</span>
            </li>
          );
        })}
      </ul>
      {isDone && finalSummary.length > 0 ? (
        <div className="rx-request-trace__final">
          {finalSummary.map((line) => (
            <div key={`${trace.requestId}-${line}`}>{line}</div>
          ))}
        </div>
      ) : null}
      {widgetStates.length > 0 ? (
        <div className="rx-request-trace__widgets-inline">
          {widgetStates[widgetStates.length - 1]}
        </div>
      ) : null}
      {canToggleHistory && !isExpanded ? (
        <button
          type="button"
          className="rx-request-trace__toggle"
          onClick={() => onToggleExpand(trace.requestId, true)}
        >
          Show history
        </button>
      ) : null}
      {isExpanded && canToggleHistory ? (
        <button
          type="button"
          className="rx-request-trace__toggle"
          onClick={() => onToggleExpand(trace.requestId, false)}
        >
          Hide history
        </button>
      ) : null}
      {trace.status === "stopped" && (
        <button
          className="rx-request-trace__restart"
          onClick={() => onRestart(trace)}
          type="button"
        >
          Restart Scenario
        </button>
      )}
    </div>
  );
}

interface LiveIndicatorProps {
  trace: RequestTraceCardType;
}

export function LiveIndicator({ trace }: LiveIndicatorProps) {
  if (trace.status !== "in_progress") return null;
  return (
    <div className="rx-chat__live-indicator" role="status" aria-live="polite">
      <span className="rx-chat__live-indicator-dot" />
      <span>{trace.compactStatus || "Processing"}</span>
    </div>
  );
}
