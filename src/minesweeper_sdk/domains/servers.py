"""Server catalog, probing, and selection domain service."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..server_selection import (
    FailoverResult,
    GameServerNode,
    ServerProbeResult,
    ServerSelectionDecision,
)

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class ServersService:
    """Public server selection facade for the redesign."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    def list_game_servers(self, *, continent: str | None = None) -> list[GameServerNode]:
        """List selectable user-facing game servers (continent != null)."""
        return self._client.game_server_catalog.list_selectable(continent=continent)

    def list_candidates(self, role: str | None = None) -> list[GameServerNode]:
        """Compatibility method: returns catalog nodes, optionally filtered by role.

        For user-facing selection use list_game_servers().
        """
        nodes = list(self._client.game_server_catalog.all_nodes)
        if role is None:
            return nodes
        return [n for n in nodes if n.role == role]

    def get_game_server(self, node_id: str) -> GameServerNode | None:
        node = self._client.game_server_catalog.get(node_id)
        if node is None or node.role != "game":
            return None
        return node

    async def probe(
        self,
        role: str = "game",
        *,
        limit: int | None = None,
        stagger_seconds: float | None = None,
    ) -> list[ServerProbeResult]:
        """Probe selectable game nodes or a role endpoint.

        For role != game, returns a single probe for the resolved endpoint if it
        is a known game-like node or endpoint hostname; otherwise empty with explicit
        behavior is not fabricated.
        """
        session = self._client._ensure_http_session()
        if role == "game":
            nodes = self._client.game_server_catalog.list_selectable()
            if limit is not None:
                nodes = nodes[: max(0, limit)]
            stagger = self._client.config.server_selection.dialog_stagger_seconds if stagger_seconds is None else stagger_seconds
            return await self._client.server_selection_policy.probe_candidates(session, nodes, stagger_seconds=stagger)
        endpoint = self._client.role_endpoint_resolver.resolve(role, user_id=self._client.auth.state.user_id)
        node = self._client.game_server_catalog.get(endpoint.node_id)
        if node is None:
            return []
        return await self._client.server_selection_policy.probe_candidates(session, [node], stagger_seconds=0.0)

    async def select_best(
        self,
        role: str = "game",
        *,
        current_node: str | None = None,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
    ) -> ServerSelectionDecision:
        return await self._client.select_server(
            role,
            current_node=current_node,
            user_lat=user_lat,
            user_lon=user_lon,
            user_country=user_country,
            maintenance_for=maintenance_for,
        )

    async def set_preference(self, server: str, *, persist: bool | None = None, apply: bool = False, **kwargs: Any) -> ServerSelectionDecision:
        return await self._client.set_game_server(server, persist=persist, apply=apply, **kwargs)

    async def failover(self, role: str = "main") -> FailoverResult:
        res: FailoverResult = await self._client.failover_role(role)
        return res
