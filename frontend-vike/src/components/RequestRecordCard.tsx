/**
 * RequestRecordCard — collapsible process record for completed requests.
 *
 * Process UX V2: Shows a compact summary by default (steps, widgets,
 * duration, cost) with an expandable detailed view (steps timeline,
 * sources, agents, cost breakdown).
 */

import { useState } from "react";
import type { RequestRecordPayload, StepRecordPayload, SourceRecordPayload } from "@/types/record";

interface RequestRecordCardProps {
  record: RequestRecordPayload;
  defaultExpanded?: boolean;
}

function fmtDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function fmtTokens(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

// ---------------------------------------------------------------------------
// Step line
// ---------------------------------------------------------------------------

function StepLine({ step }: { step: StepRecordPayload }) {
  return (
    <li className="rx-record__step">
      <span className="rx-record__step-mark">{"\u2713"}</span>
      <span className="rx-record__step-label">{step.label}</span>
      {step.agentName && (
        <span className="rx-record__step-agent">{step.agentName}</span>
      )}
      {step.widgetType && (
        <span className="rx-record__step-widget">{step.widgetType}</span>
      )}
      {(step.durationMs || 0) > 0 && (
        <span className="rx-record__step-time">{fmtDuration(step.durationMs!)}</span>
      )}
    </li>
  );
}

// ---------------------------------------------------------------------------
// Source line
// ---------------------------------------------------------------------------

function SourceLine({ source }: { source: SourceRecordPayload }) {
  const typeClass = source.sourceType === "live" ? "rx-record__source--live"
    : source.sourceType === "llm" ? "rx-record__source--llm"
    : source.sourceType === "demo" ? "rx-record__source--demo"
    : "";

  // #5: Render provider as clickable link if URL is available
  const providerEl = source.url ? (
    <a className="rx-record__source-link" href={source.url} target="_blank" rel="noopener noreferrer">
      {source.provider}
    </a>
  ) : (
    <span className="rx-record__source-provider">{source.provider}</span>
  );

  return (
    <li className={`rx-record__source ${typeClass}`}>
      {providerEl}
      <span className="rx-record__source-type">{source.sourceType}</span>
      <span className="rx-record__source-freshness">{source.freshness}</span>
      {source.tokensUsed > 0 && (
        <span className="rx-record__source-tokens">{fmtTokens(source.tokensUsed)} tok</span>
      )}
      {source.latencyMs > 0 && (
        <span className="rx-record__source-latency">{fmtDuration(source.latencyMs)}</span>
      )}
    </li>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export function RequestRecordCard({ record, defaultExpanded = false }: RequestRecordCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  const statusClass = record.status === "done" ? "rx-record--done"
    : record.status === "failed" ? "rx-record--failed"
    : "rx-record--stopped";

  const stepsCount = record.steps.length;
  const widgetsCount = record.widgetsBuilt.length;
  const hasDetails = stepsCount > 0 || record.sources.length > 0 || record.agentsUsed.length > 0;

  return (
    <div className={`rx-record ${statusClass}`} role="complementary" aria-label="Request record">
      {/* Compact view — always visible */}
      <div
        className="rx-record__compact"
        onClick={hasDetails ? () => setExpanded((v) => !v) : undefined}
        role={hasDetails ? "button" : undefined}
        tabIndex={hasDetails ? 0 : undefined}
        onKeyDown={hasDetails ? (e) => { if (e.key === "Enter" || e.key === " ") setExpanded((v) => !v); } : undefined}
      >
        <span className={`rx-record__dot rx-record__dot--${record.status}`} />
        <span className="rx-record__title">{record.taskHeader}</span>
        <span className="rx-record__meta">
          {stepsCount > 0 && <span>{stepsCount} step{stepsCount > 1 ? "s" : ""}</span>}
          {widgetsCount > 0 && <span>{widgetsCount} widget{widgetsCount > 1 ? "s" : ""}</span>}
          {record.sources.length > 0 && <span>{record.sources.length} source{record.sources.length > 1 ? "s" : ""}</span>}
          {record.durationMs > 0 && <span>{fmtDuration(record.durationMs)}</span>}
          {record.creditsCharged > 0 && <span>{record.creditsCharged} cr</span>}
          {record.dataMode && record.dataMode !== "unknown" && (
            <span className={`rx-record__mode rx-record__mode--${record.dataMode}`}>{record.dataMode}</span>
          )}
        </span>
        {hasDetails && (
          <span className="rx-record__chevron">{expanded ? "\u25BE" : "\u25B8"}</span>
        )}
      </div>

      {/* Expanded view */}
      {expanded && (
        <div className="rx-record__details">
          {/* Steps */}
          {stepsCount > 0 && (
            <section className="rx-record__section">
              <h4 className="rx-record__section-title">Steps</h4>
              <ul className="rx-record__steps">
                {record.steps.map((step) => (
                  <StepLine key={step.id} step={step} />
                ))}
              </ul>
            </section>
          )}

          {/* Sources */}
          {record.sources.length > 0 && (
            <section className="rx-record__section">
              <h4 className="rx-record__section-title">Sources</h4>
              <ul className="rx-record__sources">
                {record.sources.map((src) => (
                  <SourceLine key={src.provider} source={src} />
                ))}
              </ul>
            </section>
          )}

          {/* Agents */}
          {record.agentsUsed.length > 0 && (
            <section className="rx-record__section">
              <h4 className="rx-record__section-title">Agents</h4>
              <span className="rx-record__agents-list">
                {record.agentsUsed.join(", ")}
              </span>
            </section>
          )}

          {/* Cost */}
          {record.creditsCharged > 0 && (
            <section className="rx-record__section">
              <h4 className="rx-record__section-title">Cost</h4>
              <span className="rx-record__cost-total">{record.creditsCharged} credits</span>
              {record.costBreakdown.summary && (
                <span className="rx-record__cost-detail">{record.costBreakdown.summary}</span>
              )}
              {record.costBreakdown.totalTokens > 0 && (
                <span className="rx-record__cost-tokens">
                  {fmtTokens(record.costBreakdown.totalTokens)} tokens used
                </span>
              )}
            </section>
          )}

          {/* Duration */}
          {record.durationMs > 0 && (
            <section className="rx-record__section">
              <h4 className="rx-record__section-title">Duration</h4>
              <span>{fmtDuration(record.durationMs)} total</span>
            </section>
          )}
        </div>
      )}

      {/* #8: Bottom-line summary — always visible when available */}
      {record.finalOutcome && (
        <div className="rx-record__outcome">{record.finalOutcome}</div>
      )}
    </div>
  );
}
