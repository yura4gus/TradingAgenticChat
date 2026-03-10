import { formatRelativeTime } from "@/lib/chat-helpers";
import type { PipelineSummaryState } from "@/types/chat";

interface PipelineSummaryProps {
  summary: PipelineSummaryState;
}

export function PipelineSummary({ summary }: PipelineSummaryProps) {
  const totalMs = summary.stageMetricsMs
    ? Object.values(summary.stageMetricsMs).reduce((acc, v) => acc + (Number(v) || 0), 0)
    : 0;
  const completenessAvg = (() => {
    if (!summary.widgetCompleteness) return 0;
    const values = Object.values(summary.widgetCompleteness).map((v) => Number(v) || 0);
    if (values.length === 0) return 0;
    return values.reduce((a, b) => a + b, 0) / values.length;
  })();

  return (
    <div className="rx-pipeline-summary">
      <div className="rx-pipeline-summary__head">
        <span className="rx-pipeline-summary__title">Last Run</span>
        <span className={`rx-pipeline-summary__status rx-pipeline-summary__status--${summary.status}`}>
          {summary.status}
        </span>
      </div>
      <div className="rx-pipeline-summary__meta">
        {summary.scenario} &bull; {summary.runId.slice(0, 8)}
      </div>
      <div className="rx-pipeline-summary__stats">
        <span>Latency {totalMs}ms</span>
        <span>Completeness {(completenessAvg * 100).toFixed(0)}%</span>
        {summary.updatedAt ? <span>{formatRelativeTime(summary.updatedAt)}</span> : null}
      </div>
      {summary.error ? (
        <div className="rx-pipeline-summary__error">{summary.error}</div>
      ) : null}
    </div>
  );
}
