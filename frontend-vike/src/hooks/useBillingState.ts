import { useState, useMemo, useCallback } from "react";
import type { BillingLedgerItem, StateEvent } from "@/types/chat";

export function useBillingState(_stateEvents?: StateEvent[]) {
  const [creditsLabel, setCreditsLabel] = useState("--");
  const [commandCosts, setCommandCosts] = useState<Record<string, number>>({});
  const [billingLedger, setBillingLedger] = useState<BillingLedgerItem[]>([]);
  const [billingPanelOpen, setBillingPanelOpen] = useState(false);
  const [billingFilterSource, setBillingFilterSource] = useState<string>("all");
  const [billingFilterTask, setBillingFilterTask] = useState<string>("all");
  const [billingChargedOnly, setBillingChargedOnly] = useState(false);

  const processCreditsEvents = useCallback((events: StateEvent[]) => {
    let latestCredits: string | null = null;
    for (const ev of events) {
      if (ev.event === "credits_state") {
        const status = String(ev.status || "").trim();
        if (status) latestCredits = status;
        if (ev.commandCosts && typeof ev.commandCosts === "object") {
          setCommandCosts(ev.commandCosts as Record<string, number>);
        }
      }
      if (ev.event === "billing_ledger_state" && Array.isArray(ev.items)) {
        setBillingLedger(ev.items as BillingLedgerItem[]);
      }
    }
    if (latestCredits) {
      setCreditsLabel(latestCredits);
    }
  }, []);

  const billingRows = useMemo(() => [...billingLedger].reverse().slice(0, 20), [billingLedger]);

  const billingSources = useMemo(() => {
    const values = new Set<string>();
    for (const row of billingRows) {
      const source = String(row.source || "").trim();
      if (source) values.add(source);
    }
    return Array.from(values).sort();
  }, [billingRows]);

  const billingTasks = useMemo(() => {
    const values = new Set<string>();
    for (const row of billingRows) {
      const task = String(row.task_type || "").trim();
      if (task) values.add(task);
    }
    return Array.from(values).sort();
  }, [billingRows]);

  const filteredBillingRows = useMemo(() => {
    return billingRows.filter((row) => {
      const source = String(row.source || "");
      const task = String(row.task_type || "");
      const amount = Number(row.amount || 0);
      if (billingFilterSource !== "all" && source !== billingFilterSource) return false;
      if (billingFilterTask !== "all" && task !== billingFilterTask) return false;
      if (billingChargedOnly && !(amount > 0)) return false;
      return true;
    });
  }, [billingRows, billingFilterSource, billingFilterTask, billingChargedOnly]);

  const exportBillingRows = useCallback(() => {
    return {
      exportedAt: new Date().toISOString(),
      filters: {
        source: billingFilterSource,
        task: billingFilterTask,
        chargedOnly: billingChargedOnly,
      },
      items: filteredBillingRows,
    };
  }, [filteredBillingRows, billingFilterSource, billingFilterTask, billingChargedOnly]);

  const exportBillingJson = useCallback(() => {
    const payload = exportBillingRows();
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `billing-events-${Date.now()}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }, [exportBillingRows]);

  const copyBillingJson = useCallback(async () => {
    try {
      const payload = exportBillingRows();
      await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
    } catch {
      // clipboard may be unavailable in non-secure contexts
    }
  }, [exportBillingRows]);

  const resetBillingFilters = useCallback(() => {
    setBillingFilterSource("all");
    setBillingFilterTask("all");
    setBillingChargedOnly(false);
  }, []);

  return {
    creditsLabel,
    commandCosts,
    billingLedger,
    billingPanelOpen,
    setBillingPanelOpen,
    billingFilterSource,
    setBillingFilterSource,
    billingFilterTask,
    setBillingFilterTask,
    billingChargedOnly,
    setBillingChargedOnly,
    processCreditsEvents,
    billingRows,
    billingSources,
    billingTasks,
    filteredBillingRows,
    exportBillingJson,
    copyBillingJson,
    resetBillingFilters,
  };
}
