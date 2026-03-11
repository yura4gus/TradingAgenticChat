/**
 * ProcessFlowCard — runtime-driven step-based process indicator.
 *
 * Renders the V2 process flow as a step-based live feed:
 * - One active step (→ arrow)
 * - Completed steps above (✓ checkmark)
 * - Agent visibility when agents are running
 * - Clean single-line completion when done
 *
 * This component is a PURE RENDERER — it shows exactly what the backend sends.
 * No independent label derivation, no fake progress.
 */

import { useState } from "react";
import type { ProcessFlowState, ProcessStepPayload } from "@/types/process";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface ProcessFlowCardProps {
  flow: ProcessFlowState;
  /** "inline" anchored after user message, "bottom" after widgets */
  position?: "inline" | "bottom";
}

// ---------------------------------------------------------------------------
// Active flow card (in_progress)
// ---------------------------------------------------------------------------

function ActiveFlowCard({ flow, position }: ProcessFlowCardProps) {
  const [showHistory, setShowHistory] = useState(false);

  const { completedSteps, activeStep, agentsActive, taskHeader } = flow;

  // Show last 2 completed steps by default, full on expand
  const visibleCompleted = showHistory
    ? completedSteps
    : completedSteps.slice(-2);
  const hasHiddenHistory = completedSteps.length > visibleCompleted.length;

  return (
    <div
      className={`rx-process-flow rx-process-flow--active${position === "bottom" ? " rx-process-flow--bottom" : ""}`}
      role="status"
      aria-live="polite"
    >
      {/* Task header */}
      <div className="rx-process-flow__head">
        <span className="rx-process-flow__dot rx-process-flow__dot--active" />
        <span className="rx-process-flow__title">{taskHeader}</span>
      </div>

      {/* Step timeline */}
      <ul className="rx-process-flow__steps">
        {visibleCompleted.map((step) => (
          <StepLine key={step.id} step={step} />
        ))}
        {activeStep && <StepLine key={activeStep.id} step={activeStep} />}
      </ul>

      {/* Agent visibility */}
      {agentsActive.length > 0 && (
        <div className="rx-process-flow__agents">
          <span className="rx-process-flow__agents-icon">{"\u26A1"}</span>
          <span>
            {agentsActive.length} agent{agentsActive.length > 1 ? "s" : ""}:{" "}
            {agentsActive.join(", ")}
          </span>
        </div>
      )}

      {/* History toggle */}
      {hasHiddenHistory && (
        <button
          type="button"
          className="rx-process-flow__toggle"
          onClick={() => setShowHistory((v) => !v)}
        >
          {showHistory ? "Hide history" : `Show ${completedSteps.length - visibleCompleted.length} more`}
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Done flow card (completion)
// ---------------------------------------------------------------------------

function DoneFlowCard({ flow }: { flow: ProcessFlowState }) {
  const title = flow.completionHeader || flow.taskHeader;
  const steps = flow.completedSteps;

  return (
    <div
      className="rx-process-flow rx-process-flow--done"
      role="status"
      aria-live="polite"
    >
      <div className="rx-process-flow__head">
        <span className="rx-process-flow__dot rx-process-flow__dot--done" />
        <span className="rx-process-flow__title">{title}</span>
        <span className="rx-process-flow__status">Complete</span>
      </div>
      {steps.length > 0 && (
        <ul className="rx-process-flow__steps">
          {steps.map((step) => (
            <StepLine key={step.id} step={step} />
          ))}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Failed/Stopped flow card
// ---------------------------------------------------------------------------

function FailedFlowCard({ flow }: { flow: ProcessFlowState }) {
  const label = flow.overallStatus === "stopped" ? "Stopped" : "Failed";
  const detail = flow.completionSummary || flow.taskHeader;

  return (
    <div
      className={`rx-process-flow rx-process-flow--${flow.overallStatus}`}
      role="status"
      aria-live="polite"
    >
      <div className="rx-process-flow__head">
        <span className={`rx-process-flow__dot rx-process-flow__dot--${flow.overallStatus}`} />
        <span className="rx-process-flow__title">
          {label}: {detail}
        </span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Step line (single step in the timeline)
// ---------------------------------------------------------------------------

function StepLine({ step }: { step: ProcessStepPayload }) {
  const isActive = step.status === "active";
  const mark = isActive ? "\u2192" : "\u2713";
  const cls = isActive ? "is-active" : "is-done";

  return (
    <li className={`rx-process-flow__step ${cls}`}>
      <span className="rx-process-flow__step-mark">{mark}</span>
      <span className="rx-process-flow__step-label">{step.label}</span>
      {step.agentName && (
        <span className="rx-process-flow__step-agent">{step.agentName}</span>
      )}
    </li>
  );
}

// ---------------------------------------------------------------------------
// Main export
// ---------------------------------------------------------------------------

export function ProcessFlowCard({ flow, position = "inline" }: ProcessFlowCardProps) {
  if (!flow) return null;

  switch (flow.overallStatus) {
    case "active":
      return <ActiveFlowCard flow={flow} position={position} />;
    case "done":
      return <DoneFlowCard flow={flow} />;
    case "failed":
    case "stopped":
      return <FailedFlowCard flow={flow} />;
    default:
      return null;
  }
}

// ---------------------------------------------------------------------------
// Bottom live indicator (shows below widgets when process continues)
// ---------------------------------------------------------------------------

export function ProcessLiveIndicator({ flow }: { flow: ProcessFlowState }) {
  if (flow.overallStatus !== "active") return null;

  const label = flow.activeStep?.label || "Processing";

  return (
    <div className="rx-process-flow__live" role="status" aria-live="polite">
      <span className="rx-process-flow__live-dot" />
      <span>{label}</span>
      {flow.agentsActive.length > 0 && (
        <span className="rx-process-flow__live-agents">
          {" \u2022 "}{flow.agentsActive.join(", ")}
        </span>
      )}
    </div>
  );
}
