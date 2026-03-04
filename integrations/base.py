"""Base integration interface for all Phase 4 services."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

from pydantic import BaseModel


class IntegrationStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    DEGRADED = "degraded"
    ERROR = "error"


class IntegrationHealth(BaseModel):
    """Health status of an integration."""

    name: str
    status: IntegrationStatus = IntegrationStatus.DISCONNECTED
    latency_ms: float = 0
    last_check: str = ""
    message: str = ""


class BaseIntegration(ABC):
    """Abstract base for all platform integrations.

    Each integration provides:
    - Health check
    - Connection lifecycle
    - Standard error handling
    """

    name: str = "base"

    @abstractmethod
    async def connect(self) -> bool:
        """Establish connection to the service."""
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to the service."""
        ...

    @abstractmethod
    async def health_check(self) -> IntegrationHealth:
        """Check service health."""
        ...

    async def safe_call(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Execute a service call with error handling.

        Returns None if the service is unavailable (graceful degradation).
        """
        try:
            return await func(*args, **kwargs)
        except Exception:
            return None
