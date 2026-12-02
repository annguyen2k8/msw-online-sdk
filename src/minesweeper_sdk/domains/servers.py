"""Server discovery, probing, and selection domain service."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..server_selection import ServerCandidate, ServerProbeResult, ServerSelectionDecision

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class ServersService:
    """Public server selection/failover facade."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    def list_candidates(self, role: str | None = None) -> list[ServerCandidate]:
        nodes = self._client.server_selector.nodes
        if role is None:
            return list(nodes)
        return [n for n in nodes if n.role == role]

    async def probe(self, role: str = "main", *, limit: int | None = None) -> list[ServerProbeResult]:
        return await self._client.server_selector.probe_role(self._client._ensure_http_session(), role, limit=limit)

    async def select_best(self, role: str = "main", *, current_node: str | None = None) -> ServerSelectionDecision:
        return await self._client.select_server(role, current_node=current_node)

    async def failover(self, role: str = "main"):
        return await self._client.failover_role(role)
