import type { HotCommand } from "@/types/chat";

interface HotCommandsProps {
  hotCommands: HotCommand[];
  onRunCommand: (value: string, label?: string) => void;
  disabled: boolean;
  draftsCount: number;
}

export function HotCommands({ hotCommands, onRunCommand, disabled, draftsCount }: HotCommandsProps) {
  return (
    <div className="rx-quick-actions">
      <div className="rx-quick-actions__items rx-quick-actions__items--single-row">
        {hotCommands.map((item) => (
          <button
            key={item.id}
            className="rx-quick-actions__btn"
            onClick={() => onRunCommand(item.value, item.label)}
            disabled={disabled}
            title={item.costHint ? `Cost: ${item.costHint}` : undefined}
          >
            <span>{item.label}</span>
          </button>
        ))}

        {draftsCount > 0 && (
          <span className="rx-quick-actions__chip">Drafts: {draftsCount}</span>
        )}
      </div>
    </div>
  );
}
