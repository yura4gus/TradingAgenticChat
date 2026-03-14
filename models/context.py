"""Context identity — value object for multi-context addressing.

A ``ContextId`` uniquely identifies a session context:
  - ``coin:ETH``       — per-asset trading context
  - ``global:research`` — cross-asset research
  - ``portfolio:main``  — portfolio overview
  - ``execution:account:<id>`` — execution account

Usage::

    ctx = ContextId.coin("ETH")
    assert ctx.context_type == "coin"
    assert ctx.key == "ETH"
    assert str(ctx) == "coin:ETH"

    # Parse from string
    ctx2 = ContextId.parse("portfolio:main")
    assert ctx2.context_type == "portfolio"
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ContextType = Literal["coin", "global", "portfolio", "execution"]

_VALID_TYPES: frozenset[str] = frozenset({"coin", "global", "portfolio", "execution"})


@dataclass(frozen=True, slots=True)
class ContextId:
    """Immutable context identifier."""

    context_type: ContextType
    key: str

    def __post_init__(self) -> None:
        if self.context_type not in _VALID_TYPES:
            raise ValueError(
                f"Invalid context_type '{self.context_type}'. "
                f"Must be one of: {', '.join(sorted(_VALID_TYPES))}"
            )
        if not self.key:
            raise ValueError("ContextId key must be non-empty")

    def __str__(self) -> str:
        return f"{self.context_type}:{self.key}"

    # --- Factory helpers ---

    @classmethod
    def coin(cls, symbol: str) -> ContextId:
        """Create a coin context id, e.g. ``ContextId.coin("ETH")``."""
        return cls(context_type="coin", key=symbol.upper())

    @classmethod
    def global_(cls, name: str = "research") -> ContextId:
        """Create a global context id, e.g. ``ContextId.global_("research")``."""
        return cls(context_type="global", key=name)

    @classmethod
    def portfolio(cls, name: str = "main") -> ContextId:
        """Create a portfolio context id."""
        return cls(context_type="portfolio", key=name)

    @classmethod
    def execution(cls, account_id: str) -> ContextId:
        """Create an execution context id."""
        return cls(context_type="execution", key=f"account:{account_id}")

    @classmethod
    def parse(cls, raw: str) -> ContextId:
        """Parse a context id string like ``"coin:ETH"``."""
        if ":" not in raw:
            raise ValueError(f"Cannot parse ContextId from '{raw}' — expected 'type:key' format")
        ctx_type, key = raw.split(":", 1)
        return cls(context_type=ctx_type, key=key)  # type: ignore[arg-type]

    @classmethod
    def from_symbol(cls, symbol: str) -> ContextId:
        """Backward-compatible helper: symbol → coin context id."""
        return cls.coin(symbol)

    @property
    def is_coin(self) -> bool:
        return self.context_type == "coin"

    @property
    def symbol(self) -> str:
        """Return the coin symbol (only valid for coin contexts)."""
        if self.context_type != "coin":
            raise ValueError(f"Cannot get symbol from {self.context_type} context")
        return self.key
