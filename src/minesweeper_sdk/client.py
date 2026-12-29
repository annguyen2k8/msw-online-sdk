"""Public async client interface for minesweeper_sdk."""

import asyncio
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import aiohttp

from ._diagnostics import format_diag
from .auth.authorization import AuthorizationManager
from .auth.persistence import load_session_file
from .auth.session import SessionInfo
from .config import CLIENT_BUILD_VERSION, ClientConfig
from .domains import (
    AccountService,
    ArenaService,
    ChampionshipService,
    ChatService,
    EquipmentService,
    EventsService,
    GameplayService,
    HelpService,
    LeaderboardsService,
    MarketplaceService,
    MultiplayerService,
    PlayerService,
    QuestsService,
    ServersService,
    ShopService,
)
from .domains._helpers import require_positive_int
from .events.dispatcher import EventDispatcher, EventHandler
from .events.registry import EventRegistry
from .exceptions import ConfigError, ConnectionClosedError, RPCResponseError, RPCTimeoutError, ValidationError
from .metadata_sync import sync_metadata_catalog
from .models import (
    CapabilitySummary,
    ClientDiagnostics,
    ConnectionStatus,
    ControllerMetadata,
    PlayerProfile,
    PlayerSearchResult,
    RPCResponse,
)
from .profile_metadata import MetadataCatalog, load_latest_profile_metadata_catalog
from .roles.manager import KNOWN_ROLES, RoleManager
from .rpc.dispatcher import RPCDispatcher
from .rpc.registry import ControllerRegistry
from .schemas.loader import SchemaLoader
from .schemas.validator import SchemaValidator
from .server_selection import (
    BEST_SENTINEL,
    GameServerCatalog,
    RoleEndpointResolver,
    ServerPreferenceStore,
    ServerSelectionDecision,
    ServerSelectionPolicy,
)
from .transport.http import HttpBootstrapClient

logger = logging.getLogger("minesweeper_sdk.client")


class MinesweeperClient:
    """Async-first client for the publicly observable minesweeper.online protocol."""

    def __init__(self, config: ClientConfig | None = None) -> None:
        self.config = config or ClientConfig()
        loader = SchemaLoader(self.config.protocol_root)

        self.controllers = ControllerRegistry(loader.load_controllers())
        self.events_registry = EventRegistry(loader.load_events())
        self.validator = SchemaValidator(max_payload_bytes=self.config.max_payload_bytes)
        self.events = EventDispatcher(self.events_registry)

        self._http_client = HttpBootstrapClient(
            base_url=self.config.base_url,
            user_agent=self.config.user_agent,
            timeout=self.config.connect_timeout,
        )
        self.auth = AuthorizationManager(self._http_client, self.config.auth)
        self.rpc = RPCDispatcher(
            registry=self.controllers,
            validator=self.validator,
            client_version=self.config.client_version,
            request_timeout=self.config.request_timeout,
            rate_limit_interval=self.config.rate_limit_interval,
            allow_state_changing=self.config.allow_state_changing,
            allow_unsafe=self.config.allow_unsafe_controllers,
            write_policy=self.config.write_policy,
        )
        sel_cfg = self.config.server_selection
        self.game_server_catalog = GameServerCatalog(
            protocol_root=self.config.protocol_root,
            environment=sel_cfg.environment,
            base_domain=sel_cfg.base_domain,
            ws_path=self.config.ws_path,
        )
        self.role_endpoint_resolver = RoleEndpointResolver(
            catalog=self.game_server_catalog,
            environment=sel_cfg.environment,
            base_domain=sel_cfg.base_domain,
            ws_path=self.config.ws_path,
        )
        self.server_selection_policy = ServerSelectionPolicy(
            catalog=self.game_server_catalog,
            mode=sel_cfg.mode,
            preferred_server=sel_cfg.preferred_server,
            probe_timeout=sel_cfg.probe_timeout,
            probe_kind=sel_cfg.probe_kind,
            best_stagger_seconds=sel_cfg.best_stagger_seconds,
            dialog_stagger_seconds=sel_cfg.dialog_stagger_seconds,
        )
        self._server_preference_store = ServerPreferenceStore(
            Path(sel_cfg.preference_file) if sel_cfg.preference_file else None
        )
        self._server_preference = self._server_preference_store.load() if sel_cfg.persist_preference else (sel_cfg.preferred_server or BEST_SENTINEL)
        self._server_preference_needs_apply = True

        self.roles = RoleManager(
            config=self.config,
            auth_manager=self.auth,
            tracker=self.rpc.tracker,
            event_dispatcher=self.events,
            catalog=self.game_server_catalog,
            endpoint_resolver=self.role_endpoint_resolver,
            on_old_version_event=self._on_protocol_old_version_event,
        )
        self._http_session: aiohttp.ClientSession | None = None
        self._profile_cache: dict[int, tuple[float, PlayerProfile]] = {}
        self._cache_hits = 0
        self._cache_misses = 0
        self._client_version_synced = False
        self._configured_client_version = self.config.client_version
        self._discovered_client_version: int | None = None
        self._active_client_version = self.config.client_version
        self._client_version_stale = False
        self._client_version_refresh_lock = asyncio.Lock()
        self._client_version_refresh_task: asyncio.Task[Any] | None = None
        self._metadata_catalog: MetadataCatalog | None = None
        self._closed = False

        self.auth.bind_client_hooks(
            http_session_getter=self._ensure_http_session,
            sign_in_sender=self._send_sign_in_rpc,
            user_2fa_sender=self._send_user_2fa_rpc,
            disconnect_all=self._disconnect_roles_and_cache,
            on_user_change=self.clear_profile_cache,
        )

        # Domain service facades
        self.gameplay = GameplayService(self)
        self.multiplayer = MultiplayerService(self)
        self.leaderboards = LeaderboardsService(self)
        self.quests = QuestsService(self)
        self.arena = ArenaService(self)
        self.equipment = EquipmentService(self)
        self.marketplace = MarketplaceService(self)
        self.events_api = EventsService(self)
        self.championship = ChampionshipService(self)
        self.shop = ShopService(self)
        self.help = HelpService(self)
        self.chat = ChatService(self)
        self.account = AccountService(self)
        self.player = PlayerService(self)
        self.servers = ServersService(self)

    @classmethod
    async def from_session_file(
        cls,
        path: str | Path,
        *,
        config: ClientConfig | None = None,
        game_server: str | None = None,
        persist_server: bool | None = None,
        apply_server: bool = False,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
        connect_role: str | None = None,
    ) -> MinesweeperClient:
        """Create and authenticate a MinesweeperClient from an opt-in session file.

        If `game_server` is provided, the selectable game server preference is set
        before session restoration. Applying a server reinitializes role context
        only; session portability across servers is UNKNOWN and not assumed.
        If `connect_role` is provided, the role is connected after successful restore.
        """
        stored = load_session_file(path)
        base_cfg = config or ClientConfig()
        effective_cfg = replace(base_cfg, auth=stored.to_auth_config(auto_authorize=False))
        client = cls(effective_cfg)
        try:
            client._ensure_http_session()
            if game_server is not None:
                # Set preference before restore; instance resolution may require user_id.
                # We do not guess instance when user_id is unknown.
                if not isinstance(game_server, str) or not game_server.strip():
                    raise ValidationError("server must be a non-empty string")
                server = game_server.strip()
                if server != BEST_SENTINEL:
                    node = client.game_server_catalog.get(server)
                    if node is None or not node.selectable:
                        raise ValidationError(f"server '{server}' is not a selectable game node")
                client._server_preference = server
                client.server_selection_policy.preferred_server = None if server == BEST_SENTINEL else server
                do_persist = client.config.server_selection.persist_preference if persist_server is None else persist_server
                if do_persist:
                    client._server_preference_store.save(server)
                client._server_preference_needs_apply = True
            await client.auth.restore_session(path)
            if game_server is not None:
                # Resolve now that user_id may be known; apply only when explicitly requested.
                await client.set_game_server(
                    client._server_preference,
                    persist=False,
                    apply=apply_server,
                    user_lat=user_lat,
                    user_lon=user_lon,
                    user_country=user_country,
                    maintenance_for=maintenance_for,
                )
            if connect_role is not None:
                await client.connect_role(connect_role)
            return client
        except BaseException:
            await client.close()
            raise

    async def __aenter__(self) -> MinesweeperClient:
        self._closed = False
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        if self.config.auth.auto_authorize:
            await self.authorize()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    @property
    def capabilities(self) -> CapabilitySummary:
        all_ctrls = self.controllers.list_all()
        return CapabilitySummary(
            client_version=self.rpc.client_version,
            total_controllers=len(all_ctrls),
            safe_public_controllers=sum(1 for c in all_ctrls if c.is_safe_public),
            runtime_verified_controllers=sum(1 for c in all_ctrls if c.runtime_status == "runtime-response-verified"),
            typed_events=len(self.events_registry.list_typed()),
            protocol_events=len(self.events_registry.list_protocol()),
            roles=KNOWN_ROLES,
            live_session_active=self.auth.state.is_active,
        )

    @property
    def configured_client_version(self) -> int:
        """Version explicitly provided by config/caller (never auto-overwritten)."""
        return self._configured_client_version

    @property
    def discovered_client_version(self) -> int | None:
        """Last homepage-discovered frontend build version, if any."""
        return self._discovered_client_version

    @property
    def active_client_version(self) -> int:
        """Version currently applied to RPC dispatch."""
        return self._active_client_version

    @property
    def metadata_catalog(self) -> MetadataCatalog:
        """Active profile metadata catalog (synced or latest bundled)."""
        return self._metadata_catalog if self._metadata_catalog is not None else load_latest_profile_metadata_catalog()

    @property
    def connection_status(self) -> ConnectionStatus:
        return ConnectionStatus(
            authorized=self.auth.state.is_active,
            session_active=self.auth.state.is_active,
            roles=self.roles.statuses(),
        )

    @property
    def server_preference(self) -> str:
        return self._server_preference

    @property
    def selected_game_server(self) -> str | None:
        return self.roles.selected_game_node

    @property
    def resolved_game_instance(self) -> str | None:
        return self.roles.resolved_game_instance

    @property
    def server_selector(self) -> Any:
        """Backward-compatible alias to catalog+policy facade."""
        from .server_selection import ServerSelector
        return ServerSelector(
            protocol_root=self.config.protocol_root,
            mode=self.config.server_selection.mode,
            preferred_server=self.config.server_selection.preferred_server,
            probe_timeout=self.config.server_selection.probe_timeout,
            probe_kind=self.config.server_selection.probe_kind,
            environment=self.config.server_selection.environment,
            base_domain=self.config.server_selection.base_domain,
        )

    @property
    def diagnostics(self) -> ClientDiagnostics:
        """Return a non-secret runtime observability snapshot."""
        statuses = self.roles.statuses()
        return ClientDiagnostics(
            authorized=self.auth.state.is_active,
            authenticated=self.auth.is_authenticated,
            session_active=self.auth.state.is_active,
            active_roles=[r for r, st in statuses.items() if st.connected],
            reconnect_counts={r: st.reconnect_attempts for r, st in statuses.items()},
            pending_rpc_count=self.rpc.tracker.pending_count,
            event_subscriber_count=self.events.subscriber_count,
            events_dispatched=self.events.dispatched_count,
            events_dropped=self.events.dropped_count,
            event_overflows=self.events.overflow_count,
            profile_cache_size=len(self._profile_cache),
            profile_cache_hits=self._cache_hits,
            profile_cache_misses=self._cache_misses,
        )

    def get_controller(self, name: str) -> ControllerMetadata:
        return self.controllers.get(name)

    def on_event(self, event_name: str, handler: EventHandler) -> Callable[[], None]:
        return self.events.subscribe(event_name, handler)

    def _ensure_http_session(self) -> aiohttp.ClientSession:
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        return self._http_session

    async def _disconnect_roles_and_cache(self) -> None:
        self._profile_cache.clear()
        await self.roles.close_all()

    async def _send_main_auth_rpc(
        self,
        controller: str,
        req_payload: dict[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Internal controlled auth RPC invocation on role 'main'."""
        await asyncio.sleep(0)
        t0 = time.monotonic()
        conn = self.roles.get_connection("main")
        if conn is None or not conn.transport.connected or not conn.authorized:
            await self.connect_role("main")
            conn = self.roles.get_connection("main")
        if conn is None or not conn.transport.connected or not conn.authorized:
            logger.warning(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_no_authorized_connection",
                    "controller": controller,
                    "role": "main",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self.config.request_timeout if timeout is None else timeout,
                    "request_sent": False,
                    "transport_connected": bool(conn and conn.transport.connected),
                    "authorized": bool(conn and conn.authorized),
                    "pending_rpc_count": self.rpc.tracker.pending_count,
                    "exception_type": "ConnectionClosedError",
                }),
                extra={
                    "stage": "auth_rpc_no_authorized_connection",
                    "controller": controller,
                    "role": "main",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self.config.request_timeout if timeout is None else timeout,
                    "request_sent": False,
                    "transport_connected": bool(conn and conn.transport.connected),
                    "authorized": bool(conn and conn.authorized),
                    "pending_rpc_count": self.rpc.tracker.pending_count,
                    "exception_type": "ConnectionClosedError",
                },
            )
            raise ConnectionClosedError("No authorized connection available for role 'main'")
        await self.refresh_client_version()
        req_id, fut = self.rpc.tracker.allocate_and_register(self.rpc._allocator, conn.node, controller)
        wire = [controller, req_payload, req_id, self.rpc.client_version]
        eff_timeout = self.config.request_timeout if timeout is None else timeout
        request_sent = False
        try:
            await conn.transport.send_event("request", wire)
            request_sent = True
            logger.debug(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_request_sent",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                }),
                extra={
                    "stage": "auth_rpc_request_sent",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                },
            )
            resp = await asyncio.wait_for(fut, timeout=eff_timeout)
            logger.debug(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_response_received",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                }),
                extra={
                    "stage": "auth_rpc_response_received",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                },
            )
            return resp.payload if isinstance(resp.payload, dict) else {}
        except TimeoutError as exc:
            self.rpc.tracker.cancel(conn.node, req_id)
            logger.warning(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_response_timeout",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                }),
                extra={
                    "stage": "auth_rpc_response_timeout",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                },
            )
            raise RPCTimeoutError(f"{controller} timed out after {eff_timeout}s") from exc
        except RPCResponseError as exc:
            self.rpc.tracker.cancel(conn.node, req_id)
            if exc.handler_name == "OldVersionEvent":
                changed = await self._handle_old_version_recovery()
                msg = str(exc)
                if changed:
                    msg += (
                        f" Client build updated to {self._active_client_version}; "
                        "caller must explicitly retry this operation (no automatic SignInWS/RPC replay)."
                    )
                else:
                    msg += (
                        " Client build refresh did not detect a newer version; "
                        "caller may retry later or force refresh_client_version(force=True)."
                    )
                raise RPCResponseError(
                    msg,
                    controller=exc.controller or controller,
                    handler_name=exc.handler_name,
                    req_id=exc.req_id,
                ) from exc
            logger.warning(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_error",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                }),
                extra={
                    "stage": "auth_rpc_error",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                },
            )
            raise
        except BaseException as exc:
            self.rpc.tracker.cancel(conn.node, req_id)
            logger.warning(
                format_diag('auth_rpc_stage', {
                    "stage": "auth_rpc_error",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                }),
                extra={
                    "stage": "auth_rpc_error",
                    "controller": controller,
                    "role": "main",
                    "req_id": req_id,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": eff_timeout,
                    "request_sent": request_sent,
                    "transport_connected": conn.transport.connected,
                    "authorized": conn.authorized,
                    "pending_rpc_count": self.rpc.tracker.pending_count_for_node(conn.node),
                    "exception_type": type(exc).__name__,
                },
            )
            raise

    async def _send_sign_in_rpc(
        self,
        username_or_email: str,
        password: str,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Internal controlled SignInWS invocation used strictly by auth.login()."""
        return await self._send_main_auth_rpc(
            "SignInWS",
            {"usernameOrEmail": username_or_email, "password": password},
            timeout=timeout,
        )

    async def _send_user_2fa_rpc(
        self,
        req_payload: dict[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Internal controlled User2faWS invocation used strictly by auth.complete_2fa()/resend_2fa()."""
        return await self._send_main_auth_rpc("User2faWS", req_payload, timeout=timeout)

    def _is_local_base_url(self) -> bool:
        return "127.0.0.1" in self.config.base_url or "localhost" in self.config.base_url

    def _on_protocol_old_version_event(self, handler_name: str, controller: str | None, req_id: int | None) -> None:
        if handler_name != "OldVersionEvent":
            return
        self.mark_client_version_stale(reason="OldVersionEvent")

    def _can_auto_refresh_client_version(self) -> bool:
        return (
            self._configured_client_version == CLIENT_BUILD_VERSION
            and self.config.auto_resolve_client_version
        )

    def _apply_client_version(self, version: int) -> bool:
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            return False
        if version == self._active_client_version:
            return False
        previous = self._active_client_version
        self.rpc.set_client_version(version)
        self._active_client_version = self.rpc.client_version
        logger.debug(
            "Applied client build version update (previous=%s active=%s configured=%s discovered=%s)",
            previous,
            self._active_client_version,
            self._configured_client_version,
            self._discovered_client_version,
        )
        return True

    async def _fetch_discovered_build_version(self) -> int | None:
        fetcher = getattr(self._http_client, "fetch_client_build_version", None)
        if fetcher is None:
            return None
        resolved = await fetcher(self._ensure_http_session())
        if isinstance(resolved, int) and not isinstance(resolved, bool) and resolved > 0:
            return resolved
        return None

    async def _perform_client_version_refresh(self) -> int:
        resolved = await self._fetch_discovered_build_version()
        if resolved is not None:
            self._discovered_client_version = resolved
            previous = self._active_client_version
            changed = self._apply_client_version(resolved)
            self._client_version_stale = False
            self._client_version_synced = True
            if changed:
                await self.events.dispatch(
                    "client_version_changed",
                    {
                        "previous_version": previous,
                        "active_version": self._active_client_version,
                        "discovered_version": self._discovered_client_version,
                        "configured_version": self._configured_client_version,
                        "source": "homepage",
                        "requires_caller_retry": False,
                    },
                )
            return self.rpc.client_version

        logger.debug(
            "Client build discovery unavailable; keeping active client_version=%s (configured=%s discovered=%s)",
            self.rpc.client_version,
            self._configured_client_version,
            self._discovered_client_version,
        )
        self._client_version_synced = True
        self._client_version_stale = False
        return self.rpc.client_version

    async def refresh_client_version(self, *, force: bool = False) -> int:
        """Resolve public frontend build version with cache/single-flight safety.

        - Only auto-updates when client_version was not explicitly overridden.
        - Uses homepage discovery (`index-{build}.js` preferred); if missing, accepts
          only consistent multi-asset versioned evidence (>=2 assets, same build).
        - Falls back safely to current/CLIENT_BUILD_VERSION on failure/insufficient evidence.
        """
        if not self._can_auto_refresh_client_version():
            self._active_client_version = self.rpc.client_version
            self._client_version_synced = True
            self._client_version_stale = False
            return self.rpc.client_version

        if self._client_version_synced and not force and not self._client_version_stale:
            return self.rpc.client_version

        # Local base URLs are commonly test/dev mocks; avoid network-style discovery unless forced.
        if self._is_local_base_url() and not force and not self._client_version_stale:
            self._client_version_synced = True
            return self.rpc.client_version

        inflight = self._client_version_refresh_task
        current = asyncio.current_task()
        if inflight is not None and inflight is current:
            return await self._perform_client_version_refresh()
        if inflight is not None and not inflight.done():
            await inflight
            return self.rpc.client_version

        async with self._client_version_refresh_lock:
            if not self._can_auto_refresh_client_version():
                self._active_client_version = self.rpc.client_version
                self._client_version_synced = True
                self._client_version_stale = False
                return self.rpc.client_version
            if self._client_version_synced and not force and not self._client_version_stale:
                return self.rpc.client_version
            if self._is_local_base_url() and not force and not self._client_version_stale:
                self._client_version_synced = True
                return self.rpc.client_version

            inflight = self._client_version_refresh_task
            if inflight is not None and inflight is asyncio.current_task():
                return await self._perform_client_version_refresh()
            if inflight is not None and not inflight.done():
                task = inflight
            else:
                task = asyncio.create_task(self._perform_client_version_refresh(), name="msw-refresh-client-version")
                self._client_version_refresh_task = task

        try:
            await task
        finally:
            if self._client_version_refresh_task is task and task.done():
                self._client_version_refresh_task = None
        return self.rpc.client_version

    def mark_client_version_stale(self, *, reason: str = "OldVersionEvent") -> bool:
        """Mark current active version as potentially stale and schedule one refresh."""
        if not self._can_auto_refresh_client_version():
            return False
        if self._client_version_stale:
            return False
        self._client_version_stale = True
        self._client_version_synced = False
        logger.warning(
            "Client build marked stale (reason=%s active=%s configured=%s discovered=%s)",
            reason,
            self._active_client_version,
            self._configured_client_version,
            self._discovered_client_version,
        )

        existing = self._client_version_refresh_task
        if existing is not None and not existing.done():
            return True

        async def _runner() -> bool:
            previous = self._active_client_version
            await self.refresh_client_version(force=True)
            return self._active_client_version != previous

        self._client_version_refresh_task = asyncio.create_task(_runner(), name="msw-refresh-client-version")
        return True

    async def _handle_old_version_recovery(self) -> bool:
        """Run at most one stale-triggered refresh and report if version changed."""
        task = self._client_version_refresh_task
        if task is None:
            self.mark_client_version_stale(reason="OldVersionEvent")
            task = self._client_version_refresh_task
        if task is None:
            return False
        try:
            changed = await task
        except Exception:
            logger.debug("OldVersionEvent recovery refresh failed", exc_info=True)
            self._client_version_stale = False
            return False
        finally:
            if self._client_version_refresh_task is task:
                self._client_version_refresh_task = None
        self._client_version_stale = False
        changed = bool(changed)
        if changed:
            await self.events.dispatch(
                "client_version_changed",
                {
                    "active_version": self._active_client_version,
                    "discovered_version": self._discovered_client_version,
                    "configured_version": self._configured_client_version,
                    "reason": "OldVersionEvent",
                    "requires_caller_retry": True,
                },
            )
        return changed

    async def refresh_metadata_catalog(
        self,
        *,
        locale: str = "en",
        build: int | None = None,
        force: bool = False,
        cache_dir: Path | None = None,
    ) -> MetadataCatalog:
        """Sync and cache the active profile metadata catalog for ``locale``/``build``."""
        if build is not None:
            target_build = int(build)
        else:
            if self._can_auto_refresh_client_version():
                try:
                    await self.refresh_client_version(force=force)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.debug("refresh_client_version failed during metadata refresh", exc_info=True)
            target_build = self._active_client_version
        catalog = await sync_metadata_catalog(
            self._http_client,
            self._ensure_http_session(),
            build=target_build,
            locale=locale,
            cache_dir=cache_dir,
            force_refresh=force,
        )
        self._metadata_catalog = catalog
        return catalog

    async def authorize(self) -> None:
        """Bootstrap an authorized session via GET /authorize."""
        await self.refresh_client_version()
        await self.auth.authorize(self._ensure_http_session())

    async def connect(
        self,
        *,
        role: str = "main",
        session_file: str | Path | None = None,
        game_server: str | None = None,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
        persist_server: bool | None = None,
        apply_server: bool = False,
    ) -> SessionInfo:
        """Unified one-step bootstrap: optionally set game server, authorize/restore session, connect role.

        Game server selection is for the "game" role only. Setting it here updates
        preference before role connection; it does not fabricate RPCs and does not
        assume session portability across servers.
        """
        if game_server is not None:
            await self.set_game_server(
                game_server,
                persist=persist_server,
                apply=apply_server,
                user_lat=user_lat,
                user_lon=user_lon,
                user_country=user_country,
                maintenance_for=maintenance_for,
            )
        if session_file is not None:
            await self.auth.restore_session(session_file)
        elif not self.auth.state.is_active:
            await self.auth.initialize()
        await self.connect_role(role)
        return self.auth.get_session_info()

    async def select_server(
        self,
        role: str = "main",
        *,
        current_node: str | None = None,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
    ) -> ServerSelectionDecision:
        """Select a game server for the 'game' role.

        Redesign: only game-role selection is user-facing. Other roles are resolved
        deterministically via RoleEndpointResolver and are not auto-selected here.
        """
        if role != "game":
            endpoint = self.role_endpoint_resolver.resolve(role, user_id=self.auth.state.user_id)
            return ServerSelectionDecision(
                selected_node=endpoint.node_id or None,
                mode=self.server_selection_policy.mode,
                reason=endpoint.reason,
                candidates=(endpoint.node_id,) if endpoint.node_id else (),
                requested_server=current_node,
                resolved_instance=endpoint.node_id or None,
                unknowns=() if endpoint.verified else ("role endpoint mapping not verified for this role",),
            )
        preference = self._server_preference or BEST_SENTINEL
        requested = current_node or preference
        session = self._ensure_http_session()
        if requested == BEST_SENTINEL or self.server_selection_policy.mode == "best":
            decision = await self.server_selection_policy.select_best(
                session,
                user_id=self.auth.state.user_id,
                user_lat=user_lat,
                user_lon=user_lon,
                user_country=user_country,
                maintenance_for=maintenance_for,
                current_node=self.roles.selected_game_node,
            )
        else:
            decision = await self.server_selection_policy.select_manual_or_preferred(
                session,
                user_id=self.auth.state.user_id,
                requested_server=requested,
                maintenance_for=maintenance_for,
            )
        if decision.selected_node and decision.resolved_instance:
            self.roles.set_selected_game_node(decision.selected_node, resolved_instance=decision.resolved_instance)
        return decision

    async def set_game_server(
        self,
        server: str,
        *,
        persist: bool | None = None,
        apply: bool = False,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
    ) -> ServerSelectionDecision:
        """Set game server preference (_best or selectable node id) and optionally apply.

        Safety: this does not send a fake server-change RPC. Applying closes game
        connection (controlled reinit) and may reconnect if session is active.
        Session portability across servers is UNKNOWN; we do not claim it.
        """
        if not isinstance(server, str) or not server.strip():
            raise ValidationError("server must be a non-empty string")
        server = server.strip()
        if server != BEST_SENTINEL:
            node = self.game_server_catalog.get(server)
            if node is None or not node.selectable:
                raise ValidationError(f"server '{server}' is not a selectable game node")
        self._server_preference = server
        self.server_selection_policy.preferred_server = None if server == BEST_SENTINEL else server
        do_persist = self.config.server_selection.persist_preference if persist is None else persist
        if do_persist:
            self._server_preference_store.save(server)
        self._server_preference_needs_apply = True
        session = self._ensure_http_session()
        if server == BEST_SENTINEL:
            decision = await self.server_selection_policy.select_best(
                session,
                user_id=self.auth.state.user_id,
                user_lat=user_lat,
                user_lon=user_lon,
                user_country=user_country,
                maintenance_for=maintenance_for,
                current_node=self.roles.selected_game_node,
            )
        else:
            decision = await self.server_selection_policy.select_manual_or_preferred(
                session,
                user_id=self.auth.state.user_id,
                requested_server=server,
                maintenance_for=maintenance_for,
            )
        if decision.selected_node and decision.resolved_instance:
            self.roles.set_selected_game_node(decision.selected_node, resolved_instance=decision.resolved_instance)
        if apply and decision.selected_node and decision.resolved_instance:
            await self.reinitialize_server_context("game", reason="set_game_server(apply=True)")
            if self.auth.state.is_active:
                try:
                    await self.connect_role("game", node=decision.resolved_instance)
                except Exception as exc:
                    self._server_preference_needs_apply = True
                    await self.events.dispatch(
                        "server_selection_apply_failed",
                        {
                            "server_preference": self._server_preference,
                            "selected_game_server": self.roles.selected_game_node,
                            "resolved_game_instance": self.roles.resolved_game_instance,
                            "reason": f"{type(exc).__name__}: {exc}",
                            "session_portability": "UNKNOWN",
                        },
                    )
                    raise
            self._server_preference_needs_apply = False
        return decision

    async def reinitialize_server_context(self, role: str = "game", *, reason: str = "controlled reinit") -> None:
        """Controlled reinitialization for role connection state.

        Does not fabricate RPCs, does not clear credentials/session, and does not
        resend ambiguous requests. Pending RPCs for role node are failed with
        ConnectionClosedError by RoleConnection.close().
        """
        conn = self.roles.get_connection(role)
        if conn is not None:
            await conn.close()
        self._profile_cache.clear()
        await self.events.dispatch(
            "server_selection_changed",
            {
                "role": role,
                "server_preference": self._server_preference,
                "selected_game_server": self.roles.selected_game_node,
                "resolved_game_instance": self.roles.resolved_game_instance,
                "reason": reason,
            },
        )

    async def connect_role(self, role: str = "main", *, node: str | None = None) -> None:
        """Connect and authorize a specific server role."""
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        if not self.auth.state.is_active:
            raise ConfigError("Session is not authorized; call await client.authorize() first")
        await self.refresh_client_version()
        target_node = node
        if role == "game" and target_node is None:
            if self._server_preference_needs_apply or not self.roles.resolved_game_instance:
                decision = await self.select_server("game", current_node=self._server_preference)
                if decision.resolved_instance:
                    target_node = decision.resolved_instance
                    self._server_preference_needs_apply = False
                else:
                    # Fail safe: do not guess; expose reason via exception
                    raise ConfigError(f"Cannot resolve game server: {decision.reason}")
            else:
                target_node = self.roles.resolved_game_instance
        await self.roles.connect_role(role, self._http_session, node=target_node)

    async def failover_role(self, role: str = "main") -> Any:
        """V1 automatic failover removed.

        Safety: identity-bound roles, pending RPCs, and session portability are
        too risky for automatic switching. Use set_game_server/reinitialize_server_context.
        """
        from .server_selection import FailoverResult

        conn = self.roles.get_connection(role)
        node = conn.node if conn is not None else None
        return FailoverResult(
            switched=False,
            from_node=node,
            to_node=None,
            reason="automatic failover disabled in redesign; use controlled reinitialization",
        )

    async def call_rpc(
        self,
        controller: str,
        params: Any = None,
        *,
        node: str | None = None,
        expect_response: bool = True,
        timeout: float | None = None,
    ) -> RPCResponse | None:
        """Invoke a validated, safe public RPC controller on its role connection."""
        meta = self.controllers.get(controller)
        conn = self.roles.get_connection(meta.role)
        if conn is None or not conn.transport.connected or not conn.authorized:
            await self.connect_role(meta.role, node=node)
            conn = self.roles.get_connection(meta.role)
        if conn is None:
            raise ConfigError(f"No connection available for role {meta.role!r}")
        try:
            return await self.rpc.call(
                controller=controller,
                params=params,
                node=conn.node,
                transport=conn.transport,
                expect_response=expect_response,
                timeout=timeout,
            )
        except RPCResponseError as exc:
            if exc.handler_name == "OldVersionEvent":
                changed = await self._handle_old_version_recovery()
                msg = str(exc)
                if changed:
                    msg += (
                        f" Client build updated to {self._active_client_version}; "
                        "caller must explicitly retry this operation (no automatic RPC replay)."
                    )
                else:
                    msg += (
                        " Client build refresh did not detect a newer version; "
                        "caller may retry later or force refresh_client_version(force=True)."
                    )
                raise RPCResponseError(
                    msg,
                    controller=exc.controller or controller,
                    handler_name=exc.handler_name,
                    req_id=exc.req_id,
                ) from exc
            raise
        except (RPCTimeoutError, ConnectionClosedError):
            # Redesign: no automatic failover. Surface error and let caller decide.
            raise

    async def search_players(
        self,
        name: str,
        *,
        limit: int = 10,
        exact: bool = False,
        timeout: float | None = None,
    ) -> list[PlayerSearchResult]:
        """Search public players by name via SearchUserWS (role='main')."""
        query = name.strip()
        if not query:
            raise ValidationError("Player search query must not be empty")
        if limit < 1:
            raise ValidationError("limit must be >= 1")

        resp = await self.call_rpc(
            "SearchUserWS",
            {"query": query, "isFinal": exact},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return []
        raw_list = resp.payload.get("result")
        if not isinstance(raw_list, list):
            return []

        results: list[PlayerSearchResult] = []
        for item in raw_list[:limit]:
            if isinstance(item, dict) and "id" in item:
                results.append(
                    PlayerSearchResult(
                        id=int(item["id"]),
                        username=item.get("username"),
                        country=item.get("country"),
                    )
                )
        return results

    def clear_profile_cache(self) -> None:
        """Clear the in-memory player profile cache."""
        self._profile_cache.clear()

    async def get_player_profile(
        self,
        user_id: int,
        *,
        timeout: float | None = None,
        use_cache: bool = True,
    ) -> PlayerProfile | None:
        """Fetch a public player profile via GetUserDetailDataWS (role='main')."""
        require_positive_int(user_id, "user_id")

        ttl = self.config.profile_cache_ttl
        if use_cache and ttl > 0:
            cached = self._profile_cache.get(user_id)
            if cached is not None:
                expires_at, profile = cached
                if time.monotonic() < expires_at:
                    self._cache_hits += 1
                    return profile
                self._profile_cache.pop(user_id, None)
            self._cache_misses += 1

        resp = await self.call_rpc(
            "GetUserDetailDataWS",
            {"popupRandId": None, "userId": user_id},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        user = resp.payload.get("user")
        if not isinstance(user, dict) or user.get("id") is None:
            return None

        payload = resp.payload
        known_top = {
            "popupRandId",
            "user",
            "userStat",
            "seasonUserStat",
            "tokensUsed",
            "timeResults",
            "effResults",
            "noUserStatExp",
            "arenaResults",
            "allTalentPoints",
            "customTalentData",
        }
        known_user = {"id", "username", "country", "info", "deletedBy", "eliteAt", "online", "fromMobile"}
        extra = {k: v for k, v in payload.items() if k not in known_top}
        extra.update({f"user.{k}": v for k, v in user.items() if k not in known_user})
        profile = PlayerProfile(
            id=int(user["id"]),
            username=user.get("username"),
            country=user.get("country"),
            info=user.get("info"),
            online=user.get("online"),
            from_mobile=user.get("fromMobile"),
            elite_at=user.get("eliteAt"),
            deleted_by=user.get("deletedBy"),
            user_stat=payload.get("userStat"),
            season_user_stat=payload.get("seasonUserStat"),
            all_talent_points=payload.get("allTalentPoints"),
            tokens_used=payload.get("tokensUsed"),
            time_results=payload.get("timeResults"),
            eff_results=payload.get("effResults"),
            arena_results=payload.get("arenaResults"),
            no_user_stat_exp=payload.get("noUserStatExp"),
            custom_talent_data=payload.get("customTalentData"),
            popup_rand_id=payload.get("popupRandId"),
            extra=extra,
            raw_payload=dict(payload),
        )
        if use_cache and ttl > 0:
            self._profile_cache[user_id] = (time.monotonic() + ttl, profile)
        return profile

    async def get_player_profiles(
        self,
        user_ids: Sequence[int],
        *,
        max_concurrency: int = 3,
        timeout: float | None = None,
        use_cache: bool = True,
        return_exceptions: bool = False,
    ) -> list[PlayerProfile | BaseException | None]:
        """Fetch multiple public player profiles preserving input order."""
        if max_concurrency < 1:
            raise ValidationError("max_concurrency must be >= 1")
        if not user_ids:
            return []
        for uid in user_ids:
            require_positive_int(uid, "user_id")

        unique_ids = list(dict.fromkeys(user_ids))
        conn = self.roles.get_connection("main")
        if conn is None or not conn.transport.connected or not conn.authorized:
            await self.connect_role("main")

        sem = asyncio.Semaphore(max_concurrency)
        results_by_id: dict[int, PlayerProfile | BaseException | None] = {}

        async def _fetch(uid: int) -> None:
            async with sem:
                try:
                    results_by_id[uid] = await self.get_player_profile(
                        uid,
                        timeout=timeout,
                        use_cache=use_cache,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    results_by_id[uid] = exc if return_exceptions else None

        await asyncio.gather(*(_fetch(uid) for uid in unique_ids))
        return [results_by_id[uid] for uid in user_ids]

    async def close(self) -> None:
        """Idempotently close all role WebSockets, clear session state, and close HTTP session."""
        if self._closed:
            return
        self._closed = True
        self._profile_cache.clear()
        await self.roles.close_all()
        self.rpc.tracker.fail_all(ConnectionClosedError("Client closed"))
        self.events.clear()
        self.auth.close()
        if self._http_session is not None and not self._http_session.closed:
            await self._http_session.close()
        self._http_session = None
