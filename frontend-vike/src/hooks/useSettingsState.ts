import { useState, useCallback } from "react";
import type { StateEvent } from "@/types/chat";

export function useSettingsState() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [serverAssetLabel, setServerAssetLabel] = useState("--");
  const [profileMeta, setProfileMeta] = useState<{
    style: string;
    riskProfile: string;
    subscriptionTier: string;
  }>({ style: "--", riskProfile: "--", subscriptionTier: "--" });
  const [llmMeta, setLlmMeta] = useState<{
    provider: string;
    model: string;
    available: string;
    hint: string;
  }>({
    provider: "unknown",
    model: "unknown",
    available: "Claude, Qwen, Demo",
    hint: "Set LLM_PROVIDER env var to switch (auto/claude/qwen/demo)",
  });

  const processSettingsEvents = useCallback((events: StateEvent[]) => {
    let latestAssetLabel: string | null = null;
    for (const ev of events) {
      if (ev.event === "asset_state") {
        const symbol = String(ev.symbol || "").toUpperCase();
        const pair = String(ev.pair || "").toUpperCase();
        latestAssetLabel = symbol && pair ? `${symbol} (${pair})` : symbol || null;
      }
      if (ev.event === "profile_state") {
        setProfileMeta({
          style: String(ev.style || "--"),
          riskProfile: String(ev.riskProfile || "--"),
          subscriptionTier: String(ev.subscriptionTier || "--"),
        });
      }
      if (ev.event === "llm_state") {
        const available = Array.isArray(ev.available)
          ? ev.available.map((x) => String(x)).join(", ")
          : String(ev.available || "Claude, Qwen, Demo");
        setLlmMeta({
          provider: String(ev.provider || "unknown"),
          model: String(ev.model || "unknown"),
          available,
          hint: String(ev.hint || ""),
        });
      }
    }
    if (latestAssetLabel) {
      setServerAssetLabel(latestAssetLabel);
    }
  }, []);

  return {
    settingsOpen,
    setSettingsOpen,
    serverAssetLabel,
    setServerAssetLabel,
    profileMeta,
    llmMeta,
    processSettingsEvents,
  };
}
