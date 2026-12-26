"""Role-based connection manager for main, chat, game, watcher, and hint roles."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from ..auth.authorization import AuthorizationManager
from ..config import ClientConfig
from ..events.dispatcher import EventDispatcher
from ..exceptions import ConfigError
from ..models import RoleStatus
from ..rpc.correlation import PendingRequestTracker
from ..server_selection import GameServerCatalog, RoleEndpointResolver
from .connection import RoleConnection

KNOWN_ROLES = ("main", "chat", "game", "watcher", "hint")


class RoleManager:
    """Manages independent connections for the 5 discovered server roles."""

    def __init__(
        self,
        *,
        config: ClientConfig,
        auth_manager: AuthorizationManager,
        tracker: PendingRequestTracker,
        event_dispatcher: EventDispatcher,
        catalog: GameServerCatalog | None = None,
        endpoint_resolver: RoleEndpointResolver | None = None,
        on_old_version_event: Callable[[str, str | None, int | None], Any] | None = None,
    ) -> None:
        self._config = config
        self._auth = auth_manager
        self._tracker = tracker
        self._events = event_dispatcher
        self._on_old_version_event = on_old_version_event
        self._connections: dict[str, RoleConnection] = {}
        self._connect_locks: dict[str, asyncio.Lock] = {r: asyncio.Lock() for r in KNOWN_ROLES}
        self._http_session: aiohttp.ClientSession | None = None
        sel = config.server_selection
        self.catalog = catalog or GameServerCatalog(
            protocol_root=config.protocol_root,
            environment=sel.environment,
            base_domain=sel.base_domain,
            ws_path=config.ws_path,
        )
        self.endpoint_resolver = endpoint_resolver or RoleEndpointResolver(
            catalog=self.catalog,
            environment=sel.environment,
            base_domain=sel.base_domain,
            ws_path=config.ws_path,
        )
        self._selected_game_node: str | None = None
        self._resolved_game_instance: str | None = None

    @property
    def selected_game_node(self) -> str | None:
        return self._selected_game_node

    @property
    def resolved_game_instance(self) -> str | None:
        return self._resolved_game_instance

    def set_selected_game_node(self, node_id: str | None, *, resolved_instance: str | None = None) -> None:
        self._selected_game_node = node_id
        self._resolved_game_instance = resolved_instance

    def resolve_node_for_role(self, role: str, explicit_node: str | None = None) -> str:
        if role not in KNOWN_ROLES:
            raise ConfigError(f"Unknown server role: {role!r}")
        if explicit_node is not None:
            return explicit_node
        if role == "game":
            # Use resolved instance for connection when available, else selected, else fail.
            node = self._resolved_game_instance or self._selected_game_node
            if not node:
                raise ConfigError("Role 'game' requires an explicit/selected game server node")
            return node
        endpoint = self.endpoint_resolver.resolve(role, user_id=self._auth.state.user_id)
        if not endpoint.node_id or (not endpoint.verified and endpoint.node_id == ""):
            raise ConfigError(endpoint.reason)
        return endpoint.node_id

    async def connect_role(
        self,
        role: str,
        http_session: aiohttp.ClientSession,
        *,
        node: str | None = None,
        wait_authorized: bool = True,
    ) -> RoleConnection:
        self._http_session = http_session
        resolved_node = self.resolve_node_for_role(role, explicit_node=node)
        lock = self._connect_locks[role]
        async with lock:
            existing = self._connections.get(role)
            if (
                existing is not None
                and existing.transport.connected
                and (not wait_authorized or existing.authorized)
                and existing.node == resolved_node
            ):
                return existing
            if existing is not None:
                await existing.close()

            selected_game_node = resolved_node if role == "game" else self._selected_game_node
            endpoint = self.endpoint_resolver.resolve(role, user_id=self._auth.state.user_id, selected_game_node=selected_game_node)
            local_base = "127.0.0.1" in self._config.base_url or "localhost" in self._config.base_url
            ws_url = None if local_base else (endpoint.ws_url if endpoint.node_id == resolved_node and endpoint.ws_url else None)
            conn = RoleConnection(
                role=role,
                node=resolved_node,
                config=self._config,
                auth_manager=self._auth,
                tracker=self._tracker,
                event_dispatcher=self._events,
                on_reconnect_exhausted=self._make_reconnect_exhausted_handler(role, resolved_node),
                on_old_version_event=self._on_old_version_event,
                ws_url=ws_url,
            )
            await conn.connect(http_session, wait_authorized=wait_authorized)
            self._connections[role] = conn
            return conn

    def _make_reconnect_exhausted_handler(self, role: str, node: str) -> Callable[[], Awaitable[None]]:
        async def _handler() -> None:
            # Redesign safety: no automatic failover/switch. Emit explicit event.
            await self._events.dispatch(
                "server_selection_failover",
                {
                    "role": role,
                    "from_node": node,
                    "switched": False,
                    "reason": "automatic failover disabled in redesign; controlled reinitialization required",
                },
            )

        return _handler

    def get_connection(self, role: str) -> RoleConnection | None:
        return self._connections.get(role)

    def statuses(self) -> dict[str, RoleStatus]:
        out: dict[str, RoleStatus] = {}
        for role in KNOWN_ROLES:
            conn = self._connections.get(role)
            out[role] = conn.status() if conn else RoleStatus(role=role, node=None, connected=False, authorized=False)
        return out

    async def close_all(self) -> None:
        for conn in list(self._connections.values()):
            await conn.close()
        self._connections.clear()
