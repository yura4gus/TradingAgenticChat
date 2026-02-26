"""Action system for interactive widget elements.

Actions are rendered as buttons/links in HTML widgets. Each action
carries a data-action attribute that the frontend intercepts.

Action types:
  - navigate    Open a new asset tab / view
  - execute     Trigger trade execution (confirm → financial layer)
  - toggle      Expand/collapse a section
  - callback    Send a message back to the chat agent
  - external    Open an external URL
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ActionType(str, Enum):
    NAVIGATE = "navigate"
    EXECUTE = "execute"
    TOGGLE = "toggle"
    CALLBACK = "callback"
    EXTERNAL = "external"


class ActionVariant(str, Enum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    DANGER = "danger"
    GHOST = "ghost"
    SUCCESS = "success"


@dataclass
class WidgetAction:
    """An interactive action rendered inside a widget."""

    label: str
    action_type: ActionType
    payload: dict[str, str] = field(default_factory=dict)
    variant: ActionVariant = ActionVariant.PRIMARY
    icon: str = ""
    disabled: bool = False
    confirm: bool = False  # Requires confirmation dialog before executing

    def to_html(self) -> str:
        """Render the action as an HTML button element."""
        cls = f"rx-action rx-action--{self.variant.value}"
        if self.disabled:
            cls += " rx-action--disabled"

        attrs = [
            f'class="{cls}"',
            f'data-action="{self.action_type.value}"',
        ]

        for key, val in self.payload.items():
            attrs.append(f'data-{key}="{_escape(val)}"')

        if self.confirm:
            attrs.append('data-confirm="true"')

        if self.disabled:
            attrs.append('disabled="disabled"')

        icon_html = f'<span class="rx-action__icon">{self.icon}</span> ' if self.icon else ""
        label_html = f'<span class="rx-action__label">{_escape(self.label)}</span>'

        return f'<button {" ".join(attrs)}>{icon_html}{label_html}</button>'


@dataclass
class ActionGroup:
    """A group of actions rendered together."""

    actions: list[WidgetAction] = field(default_factory=list)
    layout: str = "row"  # "row" | "column" | "spread"

    def to_html(self) -> str:
        if not self.actions:
            return ""
        inner = "\n    ".join(a.to_html() for a in self.actions)
        return f'<div class="rx-actions rx-actions--{self.layout}">\n    {inner}\n</div>'


# ---------------------------------------------------------------------------
# Convenience constructors
# ---------------------------------------------------------------------------


def navigate_action(label: str, asset: str, view: str = "chat", icon: str = "") -> WidgetAction:
    return WidgetAction(
        label=label,
        action_type=ActionType.NAVIGATE,
        payload={"asset": asset, "view": view},
        variant=ActionVariant.SECONDARY,
        icon=icon,
    )


def execute_action(label: str, plan_id: str, icon: str = "") -> WidgetAction:
    return WidgetAction(
        label=label,
        action_type=ActionType.EXECUTE,
        payload={"plan-id": plan_id},
        variant=ActionVariant.PRIMARY,
        icon=icon,
        confirm=True,
    )


def callback_action(label: str, message: str, variant: ActionVariant = ActionVariant.SECONDARY,
                     icon: str = "") -> WidgetAction:
    return WidgetAction(
        label=label,
        action_type=ActionType.CALLBACK,
        payload={"message": message},
        variant=variant,
        icon=icon,
    )


def toggle_action(label: str, target: str) -> WidgetAction:
    return WidgetAction(
        label=label,
        action_type=ActionType.TOGGLE,
        payload={"target": target},
        variant=ActionVariant.GHOST,
    )


def _escape(text: str) -> str:
    """Escape HTML special characters, preserving numeric HTML entities."""
    import re
    s = str(text)
    entities: list[str] = []
    def _save(m: re.Match) -> str:
        entities.append(m.group(0))
        return f"\x00ENT{len(entities) - 1}\x00"
    s = re.sub(r"&#x?[0-9a-fA-F]+;", _save, s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#x27;")
    for i, ent in enumerate(entities):
        s = s.replace(f"\x00ENT{i}\x00", ent)
    return s
