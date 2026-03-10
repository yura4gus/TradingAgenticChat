import type { SetupStateItem } from "@/types/chat";

interface SetupTrackerProps {
  setups: SetupStateItem[];
  onAction: (actionName: string, label: string, planId?: string) => void;
  disabled: boolean;
}

function fmtPrice(value?: number): string {
  if (typeof value !== "number" || Number.isNaN(value)) return "--";
  return `$${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

function fmtPct(value?: number): string {
  if (typeof value !== "number" || Number.isNaN(value)) return "--";
  return `${value.toFixed(1)}%`;
}

export function SetupTracker({ setups, onAction, disabled }: SetupTrackerProps) {
  if (setups.length === 0) return null;
  return (
    <div className="rx-setup-tracker">
      <div className="rx-setup-tracker__head">Active Setups</div>
      <div className="rx-setup-tracker__list">
        {setups.map((setup, idx) => {
          const planId = typeof setup.planId === "string" && setup.planId ? setup.planId : `setup-${idx}`;
          const sideLabel = typeof setup.side === "string" ? setup.side.toUpperCase() : "--";
          const positionId = typeof setup.positionId === "string" ? setup.positionId : "";
          return (
            <div key={`setup-${planId}`} className="rx-setup-tracker__item">
              <div className="rx-setup-tracker__top">
                <span className="rx-setup-tracker__id">{planId.slice(0, 8)}</span>
                <span className={`rx-setup-tracker__status rx-setup-tracker__status--${setup.status}`}>{setup.status}</span>
              </div>
              <div className="rx-setup-tracker__meta">
                {setup.asset} {sideLabel}
                {setup.timeframe ? ` \u2022 ${setup.timeframe}` : ""}
                {setup.executionStatus ? ` \u2022 exec:${setup.executionStatus}` : ""}
                {positionId ? ` \u2022 pos:${positionId.slice(0, 8)}` : ""}
              </div>
              <div className="rx-setup-tracker__stats">
                <span>E {fmtPrice(setup.entry)}</span>
                <span>TP {fmtPrice(setup.target)}</span>
                <span>SL {fmtPrice(setup.stop)}</span>
                <span>Risk {fmtPct(setup.riskPct)}</span>
                <span>R/R {typeof setup.expectedRr === "number" ? setup.expectedRr.toFixed(2) : "--"}</span>
              </div>
              <div className="rx-setup-tracker__actions">
                {setup.status === "draft" && (
                  <>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("confirm_execute", `Execute ${setup.asset}`, planId)} disabled={disabled}>Execute</button>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={disabled}>Trace</button>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={disabled}>Cancel</button>
                  </>
                )}
                {(setup.status === "active" || setup.status === "confirmed") && (
                  <>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={disabled}>Trace</button>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={disabled}>Cancel</button>
                  </>
                )}
                {setup.status === "executed" && (
                  <>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={disabled}>Trace</button>
                    <button className="rx-quick-actions__btn" onClick={() => onAction("close_setup", `Close Setup ${setup.asset}`, planId)} disabled={disabled}>Close Setup</button>
                  </>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
