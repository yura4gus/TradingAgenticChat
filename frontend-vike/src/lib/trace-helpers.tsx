import React from "react";
import { DEFAULT_ASSET } from "@/lib/constants";
import type { RequestTraceCard } from "@/types/chat";

export function requestKindTitle(kind: string): string {
  const map: Record<string, string> = {
    dashboard: "Dashboard",
    trade_setup: "Setup",
    analyze: "Analysis",
    sentiment: "Mood",
    whale_tracker: "Whales",
    daily_alpha: "Alpha",
    trade_ideas: "Ideas",
    compare: "Compare",
    risk: "Risk",
    risk_overview: "Risk",
    audit: "Trace",
    orders: "Orders",
    status: "Positions",
    feed: "Flows",
    model: "Model",
    follow_up: "Follow-up",
    quick_research: "Research",
    pre_trade: "Execution",
    execution: "Execution",
    modify_setup: "Setup Update",
  };
  return map[kind] || "Request";
}

export function deriveTaskHeader(kind: string, stage: string, asset: string, userPrompt: string): string {
  const timeframeMatch = userPrompt.match(/\b(1m|5m|15m|1h|4h|1d|1w)\b/i);
  const tf = timeframeMatch ? timeframeMatch[1].toUpperCase() : "4H";
  const symbolMatch = userPrompt.match(/\b(BTC|ETH|SOL|BNB|ARB|GOLD)\b/i);
  const symbol = (symbolMatch?.[1] || asset || DEFAULT_ASSET).toUpperCase();

  const map: Record<string, string> = {
    dashboard: `${symbol} dashboard`,
    analyze: `${symbol} analysis ${tf}`,
    trade_setup: `${symbol} setup`,
    sentiment: `${symbol} mood`,
    whale_tracker: `${symbol} whales`,
    follow_up: "Follow-up",
  };
  if (map[kind]) return map[kind];
  if (/whale/i.test(stage)) return `Checking Whale Activity for ${symbol}`;
  return requestKindTitle(kind);
}

export function compactStatusFromStage(stage: string): string {
  const normalized = stage.toLowerCase();
  if (normalized.includes("whale")) return "checking whales";
  if (normalized.includes("context") || normalized.includes("snapshot")) return "collecting context";
  if (normalized.includes("mood")) return "reviewing mood";
  if (normalized.includes("flow")) return "scanning flows";
  if (normalized.includes("setup")) return "building setup";
  if (normalized.includes("dashboard")) return "building dashboard";
  if (normalized.includes("widget") || normalized.includes("building")) return "assembling widgets";
  if (normalized.includes("ready") || normalized.includes("done")) return "finishing";
  return stage || "Analyzing";
}

export function contextLineFromPrompt(prompt: string, asset: string): string {
  void prompt;
  void asset;
  return "";
}

export function widgetAssemblyStates(stages: string[]): string[] {
  const known = [
    "market snapshot",
    "mood widget",
    "whale widget",
    "flow widget",
    "setup widget",
    "summary",
  ];
  const hits = new Set<string>();
  for (const stage of stages) {
    const s = stage.toLowerCase();
    if (s.includes("snapshot") || s.includes("context")) hits.add("gathering market snapshot");
    if (s.includes("mood")) hits.add("building mood widget");
    if (s.includes("whale")) hits.add("building whale widget");
    if (s.includes("flow")) hits.add("building flow widget");
    if (s.includes("setup") || s.includes("confirm")) hits.add("building setup widget");
    if (s.includes("summary") || s.includes("ready")) hits.add("preparing summary");
  }
  const ordered = Array.from(hits);
  return ordered.sort((a, b) => known.findIndex((k) => a.includes(k)) - known.findIndex((k) => b.includes(k)));
}

export function finalSummaryLines(trace: RequestTraceCard, widgets: string[]): string[] {
  if (trace.status !== "done") return [];
  const title = requestKindTitle(trace.requestKind).replace(/^Preparing\s+|^Building\s+|^Analyzing\s+/i, "");
  const lines = [`${title} ready`];
  if (widgets.length > 0) lines.push(`${widgets.length} widgets/stages built`);
  const lastStage = trace.stages[trace.stages.length - 1] || "Summary prepared";
  lines.push(compactStatusFromStage(lastStage));
  return lines;
}

export function renderStageLabel(stage: string): React.ReactNode {
  const m = stage.match(/analysis|analyzing/i);
  if (!m || m.index == null) return stage;
  const i = m.index;
  const j = i + m[0].length;
  return (
    <>
      {stage.slice(0, i)}
      <span className="rx-analysis-word">{stage.slice(i, j)}</span>
      {stage.slice(j)}
    </>
  );
}
