import React from "react";

interface ConnectionStatusProps {
  connected: boolean;
}

/**
 * ConnectionStatus — small indicator dot showing WS connection state.
 */
export function ConnectionStatus({ connected }: ConnectionStatusProps) {
  return (
    <span
      className={`rx-status ${connected ? "rx-status--connected" : "rx-status--disconnected"}`}
      title={connected ? "Connected" : "Disconnected"}
    >
      <span className="rx-status__dot" />
      {connected ? "Online" : "Connecting..."}
    </span>
  );
}
