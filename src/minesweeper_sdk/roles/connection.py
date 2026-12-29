"""Per-role WebSocket connection wrapper."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .._diagnostics import format_diag
from ..auth.authorization import AuthorizationManager
from ..config import DEFAULT_WS_PATH, ClientConfig
from ..events.dispatcher import EventDispatcher
from ..exceptions import AuthorizedWaitTimeoutError, RPCResponseError, ServerRPCError, SessionExpiredError
from ..models import RoleStatus
from ..rpc.correlation import PendingRequestTracker
from ..transport.socketio import SocketIOPacket, SocketIOPacketType
from ..transport.websocket import SocketIOWebSocketTransport

logger = logging.getLogger("minesweeper_sdk.roles.connection")

# Protocol-level and domain-level error response handlers observed in assets/index-1064.js
# (`class extends Z` registered in `qn[...]`) that terminate a pending RPC without ApiEvent.
_PROTOCOL_ERROR_RESPONSE_HANDLERS: frozenset[str] = frozenset({
    "OldVersionEvent",
    "TooManyRequestsEvent",
    "NotFoundEvent",
    "GameDdosEvent",
    "GameMaintenanceEvent",
    "GameNotFoundEvent",
    "GameLockEvent",
    "GameHintsNotAllowedEvent",
    "MarketDisabledEvent",
    "MarketBanEvent",
    "ExchangeBanEvent",
    "StatisticsDisabledEvent",
    "PaymentUnavailableEvent",
    "ChatIpBanEvent",
    "ChatUserBanEvent",
    "ChatGlobalBanEvent",
    "ChatWaitEvent",
})


class RoleConnection:
    """Manages an independent Socket.IO connection for a single server role."""

    def __init__(
        self,
        *,
        role: str,
        node: str,
        config: ClientConfig,
        auth_manager: AuthorizationManager,
        tracker: PendingRequestTracker,
        event_dispatcher: EventDispatcher,
        on_reconnect_exhausted: Callable[[], Awaitable[None]] | None = None,
        on_old_version_event: Callable[[str, str | None, int | None], Any] | None = None,
        ws_url: str | None = None,
    ) -> None:
        self.role = role
        self.node = node
        self._config = config
        self._auth = auth_manager
        self._tracker = tracker
        self._events = event_dispatcher
        self._on_old_version_event = on_old_version_event
        self._authorized_event = asyncio.Event()
        self.authorized = False

        resolved_ws_url = ws_url or self._build_ws_url(node, config)
        self.transport = SocketIOWebSocketTransport(
            ws_url=resolved_ws_url,
            origin=config.base_url.rstrip("/"),
            auth_provider=self._auth.state.auth_handshake_payload,
            on_packet=self._handle_packet,
            reconnect=config.reconnect,
            connect_timeout=config.connect_timeout,
            auth_is_expired=lambda: self._auth.state.is_expired or self._auth.state.revoked,
            on_disconnect=self._on_transport_disconnect,
            on_error=self._on_transport_error,
            on_reconnect_exhausted=on_reconnect_exhausted,
        )

    @staticmethod
    def _build_ws_url(node: str, base_url_or_config: ClientConfig | str, ws_path: str | None = None) -> str:
        if isinstance(base_url_or_config, ClientConfig):
            config = base_url_or_config
            base_url = config.base_url
            resolved_ws_path = ws_path or config.ws_path
            if "127.0.0.1" in base_url or "localhost" in base_url:
                scheme = "wss" if base_url.startswith("https://") else "ws"
                host = base_url.split("://", 1)[1].rstrip("/")
                return f"{scheme}://{host}{resolved_ws_path}/?EIO=4&transport=websocket"
            sel = config.server_selection
            env = sel.environment
            base_domain = sel.base_domain
            host = f"{node}.{base_domain}" if env == "production" else f"{node}.localhost"
            scheme = "wss" if env == "production" else "ws"
            return f"{scheme}://{host}{resolved_ws_path}/?EIO=4&transport=websocket"

        base_url = str(base_url_or_config)
        resolved_ws_path = ws_path or DEFAULT_WS_PATH
        if "127.0.0.1" in base_url or "localhost" in base_url:
            scheme = "wss" if base_url.startswith("https://") else "ws"
            host = base_url.split("://", 1)[1].rstrip("/")
            return f"{scheme}://{host}{resolved_ws_path}/?EIO=4&transport=websocket"
        return f"wss://{node}.minesweeper.online{resolved_ws_path}/?EIO=4&transport=websocket"

    def _on_transport_error(self, reason: str, exc: Exception) -> None:
        self.authorized = False
        self._authorized_event.clear()
        pending_before = self._tracker.pending_count_for_node(self.node)
        self._tracker.fail_node(self.node, exc)
        pending_after = self._tracker.pending_count_for_node(self.node)
        diag = {
            "stage": "transport_error",
            "reason": reason,
            "role": self.role,
            "transport_connected": self.transport.connected,
            "authorized": self.authorized,
            "pending_rpc_count": pending_after,
            "pending_rpc_count_before": pending_before,
            "pending_rpc_count_after": pending_after,
            "exception_type": type(exc).__name__,
        }
        if reason in ("protocol_error", "unexpected_exception"):
            logger.warning(format_diag("role_connection_error", diag), extra=diag)
        else:
            logger.debug(format_diag("role_connection_error", diag), extra=diag)

    def _on_transport_disconnect(self) -> None:
        self.authorized = False
        self._authorized_event.clear()
        pending_before = self._tracker.pending_count_for_node(self.node)
        self._tracker.fail_node(self.node)
        pending_after = self._tracker.pending_count_for_node(self.node)
        diag = {
            "stage": "transport_disconnect",
            "role": self.role,
            "transport_connected": self.transport.connected,
            "authorized": self.authorized,
            "pending_rpc_count": pending_after,
            "pending_rpc_count_before": pending_before,
            "pending_rpc_count_after": pending_after,
        }
        logger.debug(format_diag("role_connection_disconnect", diag), extra=diag)

    async def connect(self, http_session: aiohttp.ClientSession, *, wait_authorized: bool = True) -> None:
        self._authorized_event.clear()
        self.authorized = False
        t0 = time.monotonic()
        try:
            await self.transport.connect(http_session)
        except Exception as exc:
            logger.debug(
                format_diag('role_connect_stage', {
                    "stage": "ws_connect",
                    "role": self.role,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self._config.connect_timeout,
                    "transport_connected": self.transport.connected,
                    "authorized": self.authorized,
                    "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                    "exception_type": type(exc).__name__,
                }),
                extra={
                    "stage": "ws_connect",
                    "role": self.role,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self._config.connect_timeout,
                    "transport_connected": self.transport.connected,
                    "authorized": self.authorized,
                    "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                    "exception_type": type(exc).__name__,
                },
            )
            raise
        logger.debug(
            format_diag('role_connect_stage', {
                "stage": "ws_connected_waiting_authorized",
                "role": self.role,
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "timeout_s": self._config.connect_timeout,
                "transport_connected": self.transport.connected,
                "authorized": self.authorized,
                "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
            }),
            extra={
                "stage": "ws_connected_waiting_authorized",
                "role": self.role,
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "timeout_s": self._config.connect_timeout,
                "transport_connected": self.transport.connected,
                "authorized": self.authorized,
                "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
            },
        )
        if wait_authorized:
            try:
                await asyncio.wait_for(self._authorized_event.wait(), timeout=self._config.connect_timeout)
            except TimeoutError as exc:
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                logger.warning(
                    format_diag('role_connect_stage', {
                        "stage": "authorized_wait_timeout",
                        "role": self.role,
                        "elapsed_ms": elapsed_ms,
                        "timeout_s": self._config.connect_timeout,
                        "transport_connected": self.transport.connected,
                        "authorized": self.authorized,
                        "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                        "exception_type": type(exc).__name__,
                    }),
                    extra={
                        "stage": "authorized_wait_timeout",
                        "role": self.role,
                        "elapsed_ms": elapsed_ms,
                        "timeout_s": self._config.connect_timeout,
                        "transport_connected": self.transport.connected,
                        "authorized": self.authorized,
                        "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                        "exception_type": type(exc).__name__,
                    },
                )
                self.authorized = False
                self._authorized_event.clear()
                self._tracker.fail_node(self.node)
                try:
                    await self.transport.close()
                finally:
                    pass
                raise AuthorizedWaitTimeoutError(
                    f"Role {self.role!r} did not become authorized within {self._config.connect_timeout}s"
                ) from exc
            logger.debug(
                format_diag('role_connect_stage', {
                    "stage": "authorized",
                    "role": self.role,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self._config.connect_timeout,
                    "transport_connected": self.transport.connected,
                    "authorized": self.authorized,
                    "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                }),
                extra={
                    "stage": "authorized",
                    "role": self.role,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "timeout_s": self._config.connect_timeout,
                    "transport_connected": self.transport.connected,
                    "authorized": self.authorized,
                    "pending_rpc_count": self._tracker.pending_count_for_node(self.node),
                },
            )

    def _log_late_response(
        self,
        *,
        req_id: int | None,
        sio_type: str,
        handler_name: str,
        pending_before: int,
    ) -> None:
        pending_after = self._tracker.pending_count_for_node(self.node)
        diag = {
            "stage": "late_response_ignored",
            "role": self.role,
            "req_id": req_id,
            "sio_type": sio_type,
            "event_name": "response",
            "handler_name": handler_name,
            "transport_connected": self.transport.connected,
            "authorized": self.authorized,
            "pending_rpc_count": pending_after,
            "pending_rpc_count_before": pending_before,
            "pending_rpc_count_after": pending_after,
            "exception_type": "LateResponse",
        }
        logger.debug(format_diag("rpc_late_response", diag), extra=diag)

    async def _handle_packet(self, pkt: SocketIOPacket) -> None:
        if pkt.packet_type == SocketIOPacketType.CONNECT:
            await self._events.dispatch("connect", pkt.data)
            return

        if pkt.packet_type == SocketIOPacketType.CONNECT_ERROR:
            inner = pkt.data.get("data") if isinstance(pkt.data, dict) else None
            code = inner.get("code") if isinstance(inner, dict) else None
            if code in ("SESSION_CLOSED", "SESSION_INVALID"):
                self.authorized = False
                self._authorized_event.clear()
                self._tracker.fail_node(self.node, SessionExpiredError(f"Socket.IO connect_error: {code}"))
            await self._events.dispatch("connect_error", pkt.data)
            return

        if pkt.packet_type == SocketIOPacketType.DISCONNECT:
            self.authorized = False
            self._authorized_event.clear()
            self._tracker.fail_node(self.node)
            await self._events.dispatch("disconnect", pkt.data)
            return

        if pkt.packet_type != SocketIOPacketType.EVENT or not isinstance(pkt.data, list) or not pkt.data:
            return

        ev_name = pkt.data[0]
        ev_args = pkt.data[1] if len(pkt.data) > 1 else None

        if ev_name == "authorized":
            self._auth.handle_authorized_event(ev_args)
            self.authorized = True
            self._authorized_event.set()
            await self._events.dispatch("authorized", ev_args)
        elif ev_name == "session_revoked":
            self.authorized = False
            self._authorized_event.clear()
            try:
                self._auth.handle_session_revoked(ev_args)
            except SessionExpiredError as exc:
                self._tracker.fail_all(exc)
            await self._events.dispatch("session_revoked", ev_args)
        elif ev_name == "server_error":
            self._tracker.fail_node(self.node, ServerRPCError(f"Server error: {ev_args!r}"))
            await self._events.dispatch("server_error", ev_args)
        elif ev_name == "response" and isinstance(ev_args, list) and len(ev_args) >= 3:
            req_id, handler_name, payload = ev_args[0], ev_args[1], ev_args[2]
            valid_req_id = isinstance(req_id, int) and not isinstance(req_id, bool) and req_id > 0
            safe_req_id = req_id if valid_req_id else None
            hname = str(handler_name)

            if handler_name == "SkipEvent":
                pending_before = self._tracker.pending_count_for_node(self.node)
                resolved = self._tracker.skip(self.node, req_id) if valid_req_id else False
                if not resolved:
                    self._log_late_response(
                        req_id=safe_req_id,
                        sio_type=pkt.packet_type.name,
                        handler_name="SkipEvent",
                        pending_before=pending_before,
                    )
                await self._events.dispatch("SkipEvent", payload)
            elif handler_name == "ApiEvent":
                pending_before = self._tracker.pending_count_for_node(self.node)
                result = payload[0] if isinstance(payload, list) and payload else None
                resolved = self._tracker.resolve(self.node, req_id, "ApiEvent", result) if valid_req_id else False
                if not resolved:
                    self._log_late_response(
                        req_id=safe_req_id,
                        sio_type=pkt.packet_type.name,
                        handler_name="ApiEvent",
                        pending_before=pending_before,
                    )
                await self._events.dispatch("ApiEvent", result)
            else:
                if valid_req_id and self._tracker.is_pending(self.node, req_id):
                    pending_before = self._tracker.pending_count_for_node(self.node)
                    is_known_err = hname in _PROTOCOL_ERROR_RESPONSE_HANDLERS
                    stage = "rpc_protocol_error_response" if is_known_err else "rpc_unhandled_response_handler"
                    if hname == "OldVersionEvent":
                        msg = (
                            f"RPC failed with protocol error handler {hname!r} "
                            f"(req_id={req_id}; client_version may be outdated vs server build)"
                        )
                    elif is_known_err:
                        msg = f"RPC failed with protocol error handler {hname!r} (req_id={req_id})"
                    else:
                        msg = f"RPC (req_id={req_id}) received unhandled response handler {hname!r}"
                    err = RPCResponseError(msg, handler_name=hname, req_id=req_id)
                    ctrl = self._tracker.reject(self.node, req_id, err)
                    pending_after = self._tracker.pending_count_for_node(self.node)
                    diag = {
                        "stage": stage,
                        "controller": ctrl,
                        "role": self.role,
                        "req_id": req_id,
                        "sio_type": pkt.packet_type.name,
                        "event_name": "response",
                        "handler_name": hname,
                        "transport_connected": self.transport.connected,
                        "authorized": self.authorized,
                        "pending_rpc_count": pending_after,
                        "pending_rpc_count_before": pending_before,
                        "pending_rpc_count_after": pending_after,
                        "exception_type": type(err).__name__,
                    }
                    logger.warning(format_diag(stage, diag), extra=diag)
                    if hname == "OldVersionEvent" and self._on_old_version_event is not None:
                        try:
                            self._on_old_version_event(hname, ctrl, req_id)
                        except Exception:
                            logger.debug("OldVersionEvent callback failed", exc_info=True)
                else:
                    pending_now = self._tracker.pending_count_for_node(self.node)
                    diag = {
                        "stage": "response_event_dispatched",
                        "role": self.role,
                        "req_id": safe_req_id,
                        "sio_type": pkt.packet_type.name,
                        "event_name": "response",
                        "handler_name": hname,
                        "transport_connected": self.transport.connected,
                        "authorized": self.authorized,
                        "pending_rpc_count": pending_now,
                    }
                    logger.debug(format_diag("response_event_dispatched", diag), extra=diag)
                await self._events.dispatch(hname, payload)
        else:
            await self._events.dispatch(str(ev_name), ev_args)

    def status(self) -> RoleStatus:
        return RoleStatus(
            role=self.role,
            node=self.node,
            connected=self.transport.connected,
            authorized=self.authorized,
            reconnect_attempts=self.transport.reconnect_attempts,
        )

    async def close(self) -> None:
        self.authorized = False
        self._authorized_event.clear()
        pending_before = self._tracker.pending_count_for_node(self.node)
        self._tracker.fail_node(self.node)
        pending_after = self._tracker.pending_count_for_node(self.node)
        diag = {
            "stage": "role_close",
            "role": self.role,
            "transport_connected": self.transport.connected,
            "authorized": self.authorized,
            "pending_rpc_count": pending_after,
            "pending_rpc_count_before": pending_before,
            "pending_rpc_count_after": pending_after,
        }
        logger.debug(format_diag("role_connection_closed", diag), extra=diag)
        await self.transport.close()
