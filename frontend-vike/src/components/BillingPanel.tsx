import { formatRelativeTime } from "@/lib/chat-helpers";
import type { BillingLedgerItem } from "@/types/chat";

interface BillingPanelProps {
  onClose: () => void;
  billingFilterSource: string;
  setBillingFilterSource: (v: string) => void;
  billingFilterTask: string;
  setBillingFilterTask: (v: string) => void;
  billingChargedOnly: boolean;
  setBillingChargedOnly: (v: boolean) => void;
  billingSources: string[];
  billingTasks: string[];
  filteredBillingRows: BillingLedgerItem[];
  onResetFilters: () => void;
  onCopyJson: () => void;
  onExportJson: () => void;
}

export function BillingPanel({
  onClose,
  billingFilterSource,
  setBillingFilterSource,
  billingFilterTask,
  setBillingFilterTask,
  billingChargedOnly,
  setBillingChargedOnly,
  billingSources,
  billingTasks,
  filteredBillingRows,
  onResetFilters,
  onCopyJson,
  onExportJson,
}: BillingPanelProps) {
  return (
    <div className="rx-chat__billing-panel">
      <div className="rx-chat__billing-panel-head">
        <strong>Billing Events</strong>
        <button onClick={onClose}>Close</button>
      </div>
      <div className="rx-chat__billing-filters">
        <select value={billingFilterSource} onChange={(e) => setBillingFilterSource(e.target.value)}>
          <option value="all">All sources</option>
          {billingSources.map((source) => (
            <option key={`source-${source}`} value={source}>{source}</option>
          ))}
        </select>
        <select value={billingFilterTask} onChange={(e) => setBillingFilterTask(e.target.value)}>
          <option value="all">All tasks</option>
          {billingTasks.map((task) => (
            <option key={`task-${task}`} value={task}>{task}</option>
          ))}
        </select>
        <label className="rx-chat__billing-charged-only">
          <input
            type="checkbox"
            checked={billingChargedOnly}
            onChange={(e) => setBillingChargedOnly(e.target.checked)}
          />
          Charged only
        </label>
      </div>
      <div className="rx-chat__billing-panel-actions">
        <button onClick={onResetFilters}>Reset Filters</button>
        <button onClick={onCopyJson}>Copy JSON</button>
        <button onClick={onExportJson}>Export JSON</button>
      </div>
      {filteredBillingRows.length === 0 ? (
        <div className="rx-chat__billing-empty">No billing events yet.</div>
      ) : (
        <div className="rx-chat__billing-list">
          {filteredBillingRows.map((row, idx) => {
            const amount = Number(row.amount || 0);
            const when = formatRelativeTime(String(row.created_at || ""));
            const command = String(row.command || row.task_type || "task");
            const source = String(row.source || "system");
            const balance = Number(row.balance_after ?? NaN);
            return (
              <div key={`billing-${idx}-${command}-${source}`} className="rx-chat__billing-row">
                <div className="rx-chat__billing-row-top">
                  <span className="rx-chat__billing-cmd">{command}</span>
                  <span className={`rx-chat__billing-amount ${amount > 0 ? "rx-chat__billing-amount--charged" : "rx-chat__billing-amount--free"}`}>
                    {amount > 0 ? `-${amount}` : "free"}
                  </span>
                </div>
                <div className="rx-chat__billing-row-meta">
                  <span>{source}</span>
                  {Number.isFinite(balance) ? <span>balance {balance}</span> : null}
                  {when ? <span>{when}</span> : null}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
