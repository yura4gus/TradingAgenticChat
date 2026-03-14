import React from "react";
import { ChatInput } from "./ChatInput";
import { HotCommands } from "./HotCommands";
import type { HotCommand } from "@/types/chat";

interface ChatFooterProps {
  hasStarted: boolean;
  hotCommands: HotCommand[];
  commandsBusy: boolean;
  draftsCount: number;
  inputDisabled: boolean;
  loading: boolean;
  executionPresets: { onPreset: (side: "buy" | "sell", value: string) => void; disabled: boolean } | undefined;
  onRunCommand: (value: string, label?: string) => void;
  onSend: (content: string) => void;
  onStop: () => void;
}

export function ChatFooter({
  hasStarted,
  hotCommands,
  commandsBusy,
  draftsCount,
  inputDisabled,
  loading,
  executionPresets,
  onRunCommand,
  onSend,
  onStop,
}: ChatFooterProps) {
  return (
    <footer className="rx-chat__footer">
      {hasStarted && (
        <HotCommands
          hotCommands={hotCommands}
          onRunCommand={onRunCommand}
          disabled={commandsBusy}
          draftsCount={draftsCount}
        />
      )}

      <ChatInput
        onSend={onSend}
        onStop={onStop}
        disabled={inputDisabled}
        loading={loading}
        executionPresets={hasStarted ? executionPresets : undefined}
      />
    </footer>
  );
}
