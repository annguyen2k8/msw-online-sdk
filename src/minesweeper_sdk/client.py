"""Public async client interface for minesweeper_sdk."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
import time
from typing import Any

import aiohttp

from .auth.authorization import AuthorizationManager
from .auth.persistence import load_session_file
from .auth.session import SessionInfo
from .config import ClientConfig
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
from .exceptions import ConfigError, ConnectionClosedError, RPCTimeoutError, ValidationError
from .models import CapabilitySummary, ClientDiagnostics, ConnectionStatus, ControllerMetadata, PlayerProfile, PlayerSearchResult, RPCResponse
from .roles.manager import KNOWN_ROLES, RoleManager
from .rpc.dispatcher import RPCDispatcher
from .rpc.registry import ControllerRegistry
from .schemas.loader import SchemaLoader
from .schemas.validator import SchemaValidator
from .server_selection import ServerSelectionDecision, ServerSelector
from .transport.http import HttpBootstrapClient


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
        )
        self.roles = RoleManager(
            config=self.config,
            auth_manager=self.auth,
            tracker=self.rpc.tracker,
            event_dispatcher=self.events,
        )
        self._http_session: aiohttp.ClientSession | None = None
        self._profile_cache: dict[int, tuple[float, PlayerProfile]] = {}
        self._cache_hits = 0
        self._cache_misses = 0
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
    ) -> "MinesweeperClient":
        """Create and authenticate a MinesweeperClient from an opt-in session file."""
        stored = load_session_file(path)
        base_cfg = config or ClientConfig()
        effective_cfg = replace(base_cfg, auth=stored.to_auth_config(auto_authorize=False))
        client = cls(effective_cfg)
        try:
            client._ensure_http_session()
            await client.auth.restore_session(path)
            return client
        except BaseException:
            await client.close()
            raise

    async def __aenter__(self) -> "MinesweeperClient":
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
            client_version=self.config.client_version,
            total_controllers=len(all_ctrls),
            safe_public_controllers=sum(1 for c in all_ctrls if c.is_safe_public),
            runtime_verified_controllers=sum(1 for c in all_ctrls if c.runtime_status == "runtime-response-verified"),
            typed_events=len(self.events_registry.list_typed()),
            protocol_events=len(self.events_registry.list_protocol()),
            roles=KNOWN_ROLES,
            live_session_active=self.auth.state.is_active,
        )

    @property
    def connection_status(self) -> ConnectionStatus:
        return ConnectionStatus(
            authorized=self.auth.state.is_active,
            session_active=self.auth.state.is_active,
            roles=self.roles.statuses(),
        )

    @property
    def server_selector(self) -> ServerSelector:
        return self.roles.server_selector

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
        conn = self.roles.get_connection("main")
        if conn is None or not conn.transport.connected or not conn.authorized:
            await self.connect_role("main")
            conn = self.roles.get_connection("main")
        if conn is None or not conn.transport.connected or not conn.authorized:
            raise ConnectionClosedError("No authorized connection available for role 'main'")
        req_id, fut = self.rpc.tracker.allocate_and_register(self.rpc._allocator, conn.node, controller)
        wire = [controller, req_payload, req_id, self.config.client_version]
        eff_timeout = self.config.request_timeout if timeout is None else timeout
        try:
            await conn.transport.send_event("request", wire)
            resp = await asyncio.wait_for(fut, timeout=eff_timeout)
            return resp.payload if isinstance(resp.payload, dict) else {}
        except asyncio.TimeoutError as exc:
            self.rpc.tracker.cancel(conn.node, req_id)
            raise RPCTimeoutError(f"{controller} timed out after {eff_timeout}s") from exc
        except BaseException:
            self.rpc.tracker.cancel(conn.node, req_id)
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

    async def authorize(self) -> None:
        """Bootstrap an authorized session via GET /authorize."""
        await self.auth.authorize(self._ensure_http_session())

    async def connect(
        self,
        *,
        role: str = "main",
        session_file: str | Path | None = None,
    ) -> SessionInfo:
        """Unified one-step bootstrap: authorize/restore session and connect role."""
        if session_file is not None:
            await self.auth.restore_session(session_file)
        elif not self.auth.state.is_active:
            await self.auth.initialize()
        await self.connect_role(role)
        return self.auth.get_session_info()

    async def select_server(self, role: str = "main", *, current_node: str | None = None) -> ServerSelectionDecision:
        """Probe and select a server node for a role using configured policy."""
        return await self.roles.select_node(role, self._ensure_http_session(), current_node=current_node)

    async def connect_role(self, role: str = "main", *, node: str | None = None) -> None:
        """Connect and authorize a specific server role."""
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        if not self.auth.state.is_active:
            raise ConfigError("Session is not authorized; call await client.authorize() first")
        target_node = node
        if target_node is None and role in ("chat", "watcher"):
            # Keep stable defaults, but allow preferred/manual override if explicitly configured.
            sel = self.config.server_selection
            if sel.mode != "auto" or sel.preferred_server:
                decision = await self.select_server(role)
                if decision.selected_node:
                    target_node = decision.selected_node
        await self.roles.connect_role(role, self._http_session, node=target_node)

    async def failover_role(self, role: str = "main"):
        """Attempt safe failover for a role. No-op/unsafe refusals are returned in result."""
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        return await self.roles.maybe_failover(role, self._http_session)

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
        except (RPCTimeoutError, ConnectionClosedError):
            self.roles.server_selector.mark_failure(conn.node)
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

        profile = PlayerProfile(
            id=int(user["id"]),
            username=user.get("username"),
            country=user.get("country"),
            info=user.get("info"),
            online=user.get("online"),
            from_mobile=user.get("fromMobile"),
            elite_at=user.get("eliteAt"),
            deleted_by=user.get("deletedBy"),
            user_stat=resp.payload.get("userStat"),
            season_user_stat=resp.payload.get("seasonUserStat"),
            all_talent_points=resp.payload.get("allTalentPoints"),
            tokens_used=resp.payload.get("tokensUsed"),
            time_results=resp.payload.get("timeResults"),
            eff_results=resp.payload.get("effResults"),
            arena_results=resp.payload.get("arenaResults"),
            no_user_stat_exp=resp.payload.get("noUserStatExp"),
            custom_talent_data=resp.payload.get("customTalentData"),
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
    ) -> list[PlayerProfile | None | BaseException]:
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
        results_by_id: dict[int, PlayerProfile | None | BaseException] = {}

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
