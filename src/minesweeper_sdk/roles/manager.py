"""Role-based connection manager for main, chat, game, watcher, and hint roles."""

import asyncio

import aiohttp

from ..auth.authorization import AuthorizationManager
from ..config import ClientConfig
from ..events.dispatcher import EventDispatcher
from ..exceptions import ConfigError
from ..models import RoleStatus
from ..rpc.correlation import PendingRequestTracker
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
    ) -> None:
        self._config = config
        self._auth = auth_manager
        self._tracker = tracker
        self._events = event_dispatcher
        self._connections: dict[str, RoleConnection] = {}
        self._connect_locks: dict[str, asyncio.Lock] = {r: asyncio.Lock() for r in KNOWN_ROLES}

    def resolve_node_for_role(self, role: str, explicit_node: str | None = None) -> str:
        if role not in KNOWN_ROLES:
            raise ConfigError(f"Unknown server role: {role!r}")
        if explicit_node is not None:
            return explicit_node
        if role == "main":
            node = self._auth.state.main_node
            if node is None:
                raise ConfigError("Cannot resolve 'main' shard without an authorized user_id")
            return node
        if role == "hint":
            node = self._auth.state.hint_node
            if node is None:
                raise ConfigError("Cannot resolve 'hint' shard without an authorized user_id")
            return node
        if role == "chat":
            return "chat1"
        if role == "watcher":
            return "watcher1"
        raise ConfigError("Role 'game' requires an explicit regional node (e.g. 'lon2')")

    async def connect_role(
        self,
        role: str,
        http_session: aiohttp.ClientSession,
        *,
        node: str | None = None,
        wait_authorized: bool = True,
    ) -> RoleConnection:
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

            conn = RoleConnection(
                role=role,
                node=resolved_node,
                config=self._config,
                auth_manager=self._auth,
                tracker=self._tracker,
                event_dispatcher=self._events,
            )
            await conn.connect(http_session, wait_authorized=wait_authorized)
            self._connections[role] = conn
            return conn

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
