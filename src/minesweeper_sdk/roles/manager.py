"""Role-based connection manager for main, chat, game, watcher, and hint roles."""

import asyncio

import aiohttp

from ..auth.authorization import AuthorizationManager
from ..config import ClientConfig
from ..events.dispatcher import EventDispatcher
from ..exceptions import ConfigError
from ..models import RoleStatus
from ..rpc.correlation import PendingRequestTracker
from ..server_selection import ServerSelector
from .connection import RoleConnection
from .server_selection import RoleFailoverManager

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
        self._http_session: aiohttp.ClientSession | None = None
        self._failover_tasks: dict[str, asyncio.Task[None]] = {}
        sel = config.server_selection
        self.server_selector = ServerSelector(
            protocol_root=config.protocol_root,
            mode=sel.mode,
            preferred_server=sel.preferred_server,
            probe_count=sel.probe_count,
            probe_timeout=sel.probe_timeout,
            probe_kind=sel.probe_kind,
            failure_threshold=sel.failure_threshold,
            switch_margin_ms=sel.switch_margin_ms,
            cooldown_seconds=sel.cooldown_seconds,
            max_failovers=sel.max_failovers,
        )
        self.failover = RoleFailoverManager(config=config, selector=self.server_selector, tracker=tracker)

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

    async def select_node(self, role: str, http_session: aiohttp.ClientSession, *, current_node: str | None = None):
        return await self.failover.select_node(http_session, role, current_node=current_node)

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

            conn = RoleConnection(
                role=role,
                node=resolved_node,
                config=self._config,
                auth_manager=self._auth,
                tracker=self._tracker,
                event_dispatcher=self._events,
                on_reconnect_exhausted=self._make_reconnect_exhausted_handler(role, resolved_node),
            )
            try:
                await conn.connect(http_session, wait_authorized=wait_authorized)
            except Exception:
                self.server_selector.mark_failure(resolved_node)
                raise
            self._connections[role] = conn
            self.server_selector.clear_failure(resolved_node)
            return conn

    def _make_reconnect_exhausted_handler(self, role: str, node: str):
        async def _handler() -> None:
            # Never auto-failover identity-bound/game roles; just report failure.
            self.server_selector.mark_failure(node)
            if role in ("main", "hint", "game"):
                await self._events.dispatch(
                    "server_selection_failover",
                    {"role": role, "from_node": node, "switched": False, "reason": f"{role} role is not auto-failover eligible"},
                )
                return
            if self._http_session is None or self._http_session.closed:
                await self._events.dispatch(
                    "server_selection_failover",
                    {"role": role, "from_node": node, "switched": False, "reason": "no active http session for failover"},
                )
                return
            existing = self._failover_tasks.get(role)
            if existing is not None and not existing.done():
                return

            async def _run() -> None:
                try:
                    result = await self.maybe_failover(role, self._http_session)
                    await self._events.dispatch(
                        "server_selection_failover",
                        {
                            "role": role,
                            "from_node": result.from_node,
                            "to_node": result.to_node,
                            "switched": result.switched,
                            "reason": result.reason,
                        },
                    )
                except Exception as exc:
                    await self._events.dispatch(
                        "server_selection_failover",
                        {"role": role, "from_node": node, "switched": False, "reason": f"failover error: {type(exc).__name__}"},
                    )

            self._failover_tasks[role] = asyncio.create_task(_run())

        return _handler

    async def maybe_failover(self, role: str, http_session: aiohttp.ClientSession):
        conn = self._connections.get(role)
        current = conn.node if conn is not None else None
        return await self.failover.maybe_failover(
            role=role,
            current_node=current,
            http_session=http_session,
            connect_fn=lambda r, node=None: self.connect_role(r, http_session, node=node),
        )

    def get_connection(self, role: str) -> RoleConnection | None:
        return self._connections.get(role)

    def statuses(self) -> dict[str, RoleStatus]:
        out: dict[str, RoleStatus] = {}
        for role in KNOWN_ROLES:
            conn = self._connections.get(role)
            out[role] = conn.status() if conn else RoleStatus(role=role, node=None, connected=False, authorized=False)
        return out

    async def close_all(self) -> None:
        for task in list(self._failover_tasks.values()):
            if not task.done():
                task.cancel()
        for task in list(self._failover_tasks.values()):
            if not task.done():
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._failover_tasks.clear()
        for conn in list(self._connections.values()):
            await conn.close()
        self._connections.clear()
