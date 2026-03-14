import { useState, useMemo } from "react";
import type { RuntimeState } from "@/types/runtime";

/**
 * useSettingsState — derives settings panel data from RuntimeState.
 *
 * Phase 2: Consolidated with useRuntimeState. No longer processes events
 * independently — all state derivation happens in the RuntimeState reducer.
 * This hook now only manages the UI toggle and derives display values.
 */
export function useSettingsState(runtimeState?: RuntimeState) {
  const [settingsOpen, setSettingsOpen] = useState(false);

  const profileMeta = useMemo(() => {
    if (!runtimeState?.profileState) {
      return { style: "--", riskProfile: "--", subscriptionTier: "--" };
    }
    const p = runtimeState.profileState;
    return {
      style: p.style || "--",
      riskProfile: p.riskProfile || "--",
      subscriptionTier: p.subscriptionTier || "--",
    };
  }, [runtimeState?.profileState]);

  const llmMeta = useMemo(() => {
    if (!runtimeState?.llmState) {
      return {
        provider: "unknown",
        model: "unknown",
        available: "Claude, Qwen, Demo",
        hint: "Set LLM_PROVIDER env var to switch (auto/claude/qwen/demo)",
      };
    }
    const l = runtimeState.llmState;
    return {
      provider: l.provider || "unknown",
      model: l.model || "unknown",
      available: Array.isArray(l.available)
        ? l.available.join(", ")
        : String(l.available || "Claude, Qwen, Demo"),
      hint: l.hint || "",
    };
  }, [runtimeState?.llmState]);

  return {
    settingsOpen,
    setSettingsOpen,
    profileMeta,
    llmMeta,
  };
}
