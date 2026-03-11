import React, { type Dispatch, type SetStateAction } from "react";
import { ConnectionStatus } from "./ConnectionStatus";
import { TokenTabs } from "./TokenTabs";
import { MenuIcon } from "./MenuIcon";
import { SettingsPanel } from "./SettingsPanel";
import { BillingPanel } from "./BillingPanel";
import {
  serverAssetLabel as getServerAssetLabel,
  creditsLabel as getCreditsLabel,
} from "@/hooks/useRuntimeState";
import type { RuntimeState } from "@/types/runtime";

interface ChatHeaderProps {
  compact: boolean;
  connected: boolean;
  activeToken: string | undefined;
  tokenCount: number;
  runtimeState: RuntimeState;
  isContextSwitching: boolean;
  setupState: { open: any[]; drafts: any[] };
  billing: {
    billingLedger: any[];
    billingPanelOpen: boolean;
    setBillingPanelOpen: Dispatch<SetStateAction<boolean>>;
    billingFilterSource: string;
    setBillingFilterSource: Dispatch<SetStateAction<string>>;
    billingFilterTask: string;
    setBillingFilterTask: Dispatch<SetStateAction<string>>;
    billingChargedOnly: boolean;
    setBillingChargedOnly: Dispatch<SetStateAction<boolean>>;
    billingSources: string[];
    billingTasks: string[];
    filteredBillingRows: any[];
    resetBillingFilters: () => void;
    copyBillingJson: () => void;
    exportBillingJson: () => void;
  };
  settings: {
    settingsOpen: boolean;
    setSettingsOpen: Dispatch<SetStateAction<boolean>>;
    profileMeta: { style: string; riskProfile: string; subscriptionTier: string };
    llmMeta: { provider: string; model: string; available: string; hint: string };
  };
  onToggleSidebar: () => void;
  onTokenSelect: (symbol: string) => void;
  onSetupPanelToggle: () => void;
  onSend: (content: string) => void;
}

export function ChatHeader({
  compact,
  connected,
  activeToken,
  tokenCount,
  runtimeState,
  isContextSwitching,
  setupState,
  billing,
  settings,
  onToggleSidebar,
  onTokenSelect,
  onSetupPanelToggle,
  onSend,
}: ChatHeaderProps) {
  return (
    <header className={compact ? "rx-chat__header rx-chat__header--compact" : "rx-chat__header"}>
      {!compact && (
        <div className="rx-chat__header-left">
          <button className="rx-chat__menu-btn" onClick={onToggleSidebar} title="Toggle sidebar" aria-label="Toggle sidebar">
            <MenuIcon />
          </button>
          <h1 className="rx-chat__title">RateXAI</h1>
          <ConnectionStatus connected={!!connected} />
        </div>
      )}
      {compact && (
        <div className="rx-chat__header-left">
          <h1 className="rx-chat__title">RateXAI</h1>
          <ConnectionStatus connected={!!connected} />
        </div>
      )}

      <TokenTabs activeToken={activeToken} onSelect={onTokenSelect} />
      {isContextSwitching && (
        <span className="rx-chat__context-sync" aria-live="polite">
          <span className="rx-chat__context-sync-dot" />
          Updating context
        </span>
      )}
      {!compact && tokenCount > 0 && <span className="rx-chat__tokens">{tokenCount} tokens</span>}
      <span className="rx-chat__server-asset" title="Server-side asset context">Server: {getServerAssetLabel(runtimeState)}</span>
      <span className="rx-chat__credits" title="Credit balance">Credits: {getCreditsLabel(runtimeState)}</span>
      {setupState.open.length > 0 && (
        <button
          className="rx-chat__setup-indicator"
          onClick={onSetupPanelToggle}
          title={`${setupState.open.length} active setup${setupState.open.length > 1 ? "s" : ""}`}
        >
          {setupState.open.length} setup{setupState.open.length > 1 ? "s" : ""}
        </button>
      )}
      {!compact && billing.billingLedger.length > 0 && (
        <div className="rx-chat__billing" title="Recent billing events">
          <span className="rx-chat__billing-title">Billing</span>
          <span className="rx-chat__billing-item">
            {(() => {
              const last = billing.billingLedger[billing.billingLedger.length - 1] || {};
              const amount = Number(last.amount || 0);
              const charge = amount > 0 ? `-${amount}` : "free";
              const cmd = String(last.command || last.task_type || "task");
              const bal = Number(last.balance_after ?? NaN);
              const balText = Number.isFinite(bal) ? `bal ${bal}` : "";
              return `${cmd} ${charge}${balText ? ` \u2022 ${balText}` : ""}`;
            })()}
          </span>
        </div>
      )}
      <div className="rx-chat__settings-wrap">
        <button className="rx-chat__settings-btn" onClick={() => settings.setSettingsOpen((v) => !v)} title="Settings">
          &bull;&bull;&bull;
        </button>
        {settings.settingsOpen && (
          <SettingsPanel
            onClose={() => settings.setSettingsOpen(false)}
            profileMeta={settings.profileMeta}
            llmMeta={settings.llmMeta}
            activeToken={activeToken}
            serverAssetLabel={getServerAssetLabel(runtimeState)}
            creditsLabel={getCreditsLabel(runtimeState)}
            billingPanelOpen={billing.billingPanelOpen}
            onToggleBilling={() => billing.setBillingPanelOpen((v) => !v)}
            onResetProfile={() => { settings.setSettingsOpen(false); onSend("reset profile"); }}
          />
        )}
        {billing.billingPanelOpen && (
          <BillingPanel
            onClose={() => billing.setBillingPanelOpen(false)}
            billingFilterSource={billing.billingFilterSource}
            setBillingFilterSource={billing.setBillingFilterSource}
            billingFilterTask={billing.billingFilterTask}
            setBillingFilterTask={billing.setBillingFilterTask}
            billingChargedOnly={billing.billingChargedOnly}
            setBillingChargedOnly={billing.setBillingChargedOnly}
            billingSources={billing.billingSources}
            billingTasks={billing.billingTasks}
            filteredBillingRows={billing.filteredBillingRows}
            onResetFilters={billing.resetBillingFilters}
            onCopyJson={billing.copyBillingJson}
            onExportJson={billing.exportBillingJson}
          />
        )}
      </div>
    </header>
  );
}
