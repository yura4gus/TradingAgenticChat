interface SettingsPanelProps {
  onClose: () => void;
  profileMeta: { style: string; riskProfile: string; subscriptionTier: string };
  llmMeta: { provider: string; model: string; available: string; hint: string };
  activeToken: string | undefined;
  serverAssetLabel: string;
  creditsLabel: string;
  billingPanelOpen: boolean;
  onToggleBilling: () => void;
  onResetProfile: () => void;
}

export function SettingsPanel({
  onClose,
  profileMeta,
  llmMeta,
  activeToken,
  serverAssetLabel,
  creditsLabel,
  billingPanelOpen,
  onToggleBilling,
  onResetProfile,
}: SettingsPanelProps) {
  return (
    <div className="rx-chat__settings-panel">
      <div className="rx-chat__settings-panel-head">
        <strong>Settings</strong>
        <button onClick={onClose}>Close</button>
      </div>

      <div className="rx-chat__settings-section">
        <div className="rx-chat__settings-section-title">Profile</div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Style</span>
          <span className="rx-chat__settings-value" title={profileMeta.style}>{profileMeta.style}</span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Risk Profile</span>
          <span className="rx-chat__settings-value" title={profileMeta.riskProfile}>{profileMeta.riskProfile}</span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Tier</span>
          <span className="rx-chat__settings-value" title={profileMeta.subscriptionTier}>{profileMeta.subscriptionTier}</span>
        </div>
      </div>

      <div className="rx-chat__settings-section">
        <div className="rx-chat__settings-section-title">Session</div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Active Token</span>
          <span className="rx-chat__settings-value" title={String(activeToken || "--")}>{String(activeToken || "--")}</span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Server Asset</span>
          <span className="rx-chat__settings-value" title={serverAssetLabel}>{serverAssetLabel}</span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Credits</span>
          <span className="rx-chat__settings-value" title={creditsLabel}>{creditsLabel}</span>
        </div>
      </div>

      <div className="rx-chat__settings-section">
        <div className="rx-chat__settings-section-title">LLM Configuration</div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Provider</span>
          <span className="rx-chat__settings-value" title={llmMeta.provider || "unknown"}>
            {llmMeta.provider || "unknown"}
          </span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Model</span>
          <span className="rx-chat__settings-value" title={llmMeta.model || "unknown"}>
            {llmMeta.model || "unknown"}
          </span>
        </div>
        <div className="rx-chat__settings-row">
          <span className="rx-chat__settings-key">Available</span>
          <span className="rx-chat__settings-value" title={llmMeta.available || "Claude, Qwen, Demo"}>
            {llmMeta.available || "Claude, Qwen, Demo"}
          </span>
        </div>
        {llmMeta.hint ? (
          <div className="rx-chat__settings-note">{llmMeta.hint}</div>
        ) : null}
      </div>

      <div className="rx-chat__settings-panel-actions">
        <div className="rx-chat__settings-action-row">
          <div className="rx-chat__settings-action-meta">
            <span className="rx-chat__settings-action-title">Billing Log</span>
            <span className="rx-chat__settings-action-subtitle">Inspect recent ledger events</span>
          </div>
          <button onClick={onToggleBilling}>
            {billingPanelOpen ? "Hide" : "Open"}
          </button>
        </div>
        <div className="rx-chat__settings-action-row">
          <div className="rx-chat__settings-action-meta">
            <span className="rx-chat__settings-action-title">Re-run Onboarding</span>
            <span className="rx-chat__settings-action-subtitle">Reset profile and regenerate defaults</span>
          </div>
          <button onClick={onResetProfile}>
            Run
          </button>
        </div>
      </div>
    </div>
  );
}
