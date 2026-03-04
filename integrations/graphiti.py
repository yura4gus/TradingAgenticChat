"""Graphiti integration interface.

Graphiti provides episodic memory for the agent — persisting
context across sessions, tracking user preferences over time,
and enabling the agent to recall past trades and outcomes.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from integrations.base import BaseIntegration, IntegrationHealth, IntegrationStatus


class EpisodicMemory(BaseModel):
    """A memory episode stored in Graphiti."""

    episode_id: str
    user_id: str
    event_type: str  # "trade", "analysis", "alert", "preference", "feedback"
    asset: str = ""
    summary: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = ""
    relevance_score: float = 0


class GraphitiClient(BaseIntegration):
    """Client for the Graphiti episodic memory service.

    Graphiti stores and retrieves:
    - Past trade outcomes (win/loss, P&L, patterns used)
    - User preference evolution over time
    - Agent recommendations and user feedback
    - Market condition snapshots at decision points
    - Recurring patterns in user behavior
    """

    name = "graphiti"

    def __init__(self, base_url: str = "", api_key: str = ""):
        self.base_url = base_url
        self.api_key = api_key
        self._connected = False

    async def connect(self) -> bool:
        if self.base_url:
            self._connected = True
        return self._connected

    async def disconnect(self) -> None:
        self._connected = False

    async def health_check(self) -> IntegrationHealth:
        return IntegrationHealth(
            name=self.name,
            status=IntegrationStatus.CONNECTED
            if self._connected
            else IntegrationStatus.DISCONNECTED,
            message="Graphiti memory ready" if self._connected else "Not configured",
        )

    async def store_episode(
        self,
        user_id: str,
        event_type: str,
        data: dict[str, Any],
        asset: str = "",
        summary: str = "",
    ) -> str:
        """Store a new memory episode.

        Returns episode_id.
        """
        # Stub
        return ""

    async def recall(
        self,
        user_id: str,
        query: str = "",
        event_type: str | None = None,
        asset: str | None = None,
        limit: int = 10,
    ) -> list[EpisodicMemory]:
        """Recall relevant memories for context.

        Args:
            user_id: User to recall for.
            query: Semantic search query.
            event_type: Filter by event type.
            asset: Filter by asset.
            limit: Max results.

        Returns:
            List of relevant memories, ordered by relevance.
        """
        # Stub
        return []

    async def get_user_stats(self, user_id: str) -> dict[str, Any]:
        """Get aggregated stats from user's memory.

        Returns:
            Dict with win_rate, avg_pnl, favorite_assets, etc.
        """
        # Stub
        return {
            "user_id": user_id,
            "total_trades": 0,
            "win_rate": 0,
            "avg_pnl_pct": 0,
            "favorite_assets": [],
            "preferred_patterns": [],
        }
