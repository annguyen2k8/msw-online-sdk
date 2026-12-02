"""WebSocket transport managing Engine.IO v4 + Socket.IO v5 lifecycle."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from ..config import ReconnectConfig
from ..exceptions import ConnectionClosedError, SessionExpiredError, TransportError
from .._diagnostics import format_diag
from .engineio import EngineIOHandshake, EngineIOPacketType, decode_engineio, encode_engineio
from .socketio import SocketIOPacket, SocketIOPacketType, decode_socketio, encode_socketio

PacketCallback = Callable[[SocketIOPacket], Awaitable[None]]
DisconnectCallback = Callable[[], None]
ReconnectExhaustedCallback = Callable[[], Awaitable[None] | None]

logger = logging.getLogger("minesweeper_sdk.transport.websocket")


class SocketIOWebSocketTransport:
    """Async Socket.IO v5 over Engine.IO v4 WebSocket transport."""

    def __init__(
        self,
        *,
        ws_url: str,
        origin: str,
        auth_provider: Callable[[], dict[str, Any]],
        on_packet: PacketCallback,
        reconnect: ReconnectConfig,
        connect_timeout: float = 15.0,
        auth_is_expired: Callable[[], bool] | None = None,
        on_disconnect: DisconnectCallback | None = None,
        on_reconnect_exhausted: ReconnectExhaustedCallback | None = None,
    ) -> None:
        self._ws_url = ws_url
        self._origin = origin
        self._auth_provider = auth_provider
        self._on_packet = on_packet
        self._reconnect = reconnect
        self._connect_timeout = connect_timeout
        self._auth_is_expired = auth_is_expired or (lambda: False)
        self._on_disconnect = on_disconnect
        self._on_reconnect_exhausted = on_reconnect_exhausted

        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._handshake: EngineIOHandshake | None = None
        self._connected = False
        self._closing = False
        self._reconnect_attempts = 0
        self._reconnect_lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._connected and self._ws is not None and not self._ws.closed

    @property
    def handshake(self) -> EngineIOHandshake | None:
        return self._handshake

    @property
    def reconnect_attempts(self) -> int:
        return self._reconnect_attempts

    @property
    def heartbeat_timeout_seconds(self) -> float | None:
        if self._handshake is None:
            return None
        return (self._handshake.ping_interval_ms + self._handshake.ping_timeout_ms) / 1000.0

    async def connect(self, http_session: aiohttp.ClientSession) -> None:
        """Open WebSocket, perform Engine.IO OPEN and Socket.IO CONNECT handshake."""
        self._closing = False
        t0 = time.monotonic()
        try:
            await self._open_and_handshake(http_session)
            self._reconnect_attempts = 0
            self._reader_task = asyncio.create_task(self._read_loop(http_session))
            logger.debug(
                format_diag('transport_stage', {
                    "stage": "ws_connect_handshake_ok",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "transport_connected": self.connected,
                }),
                extra={
                    "stage": "ws_connect_handshake_ok",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "transport_connected": self.connected,
                },
            )
        except Exception as exc:
            logger.warning(
                format_diag('transport_stage', {
                    "stage": "ws_connect_handshake_failed",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "transport_connected": self.connected,
                    "exception_type": type(exc).__name__,
                }),
                extra={
                    "stage": "ws_connect_handshake_failed",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "transport_connected": self.connected,
                    "exception_type": type(exc).__name__,
                },
            )
            await self.close()
            if isinstance(exc, (TransportError, SessionExpiredError)):
                raise
            raise TransportError(f"WebSocket connection failed: {exc}") from exc

    async def _open_and_handshake(self, http_session: aiohttp.ClientSession) -> None:
        if self._auth_is_expired():
            raise SessionExpiredError("Cannot connect: session ticket is expired")
        self._ws = await http_session.ws_connect(
            self._ws_url,
            origin=self._origin,
            timeout=aiohttp.ClientWSTimeout(ws_close=self._connect_timeout),
        )
        msg = await asyncio.wait_for(self._ws.receive(), timeout=self._connect_timeout)
        if msg.type != aiohttp.WSMsgType.TEXT:
            raise TransportError(f"Expected Engine.IO OPEN text frame, got {msg.type}")
        eio_pkt = decode_engineio(msg.data)
        if eio_pkt.packet_type != EngineIOPacketType.OPEN or eio_pkt.handshake is None:
            raise TransportError(f"Expected Engine.IO OPEN packet, got {eio_pkt.packet_type}")
        self._handshake = eio_pkt.handshake

        sio_connect = encode_socketio(SocketIOPacketType.CONNECT, self._auth_provider())
        await self._ws.send_str(encode_engineio(EngineIOPacketType.MESSAGE, sio_connect))
        self._connected = True

    async def send_event(self, event_name: str, data: Any = None, *, ack_id: int | None = None) -> None:
        """Send a Socket.IO EVENT packet over Engine.IO MESSAGE."""
        if not self.connected or self._ws is None:
            raise ConnectionClosedError("Cannot send event: WebSocket is not connected")
        payload = [event_name] if data is None else [event_name, data]
        sio_raw = encode_socketio(SocketIOPacketType.EVENT, payload, ack_id=ack_id)
        await self._ws.send_str(encode_engineio(EngineIOPacketType.MESSAGE, sio_raw))

    async def send_pong(self, data: str = "") -> None:
        """Reply to an Engine.IO PING packet."""
        if self._ws is not None and not self._ws.closed:
            await self._ws.send_str(encode_engineio(EngineIOPacketType.PONG, data))

    async def _read_loop(self, http_session: aiohttp.ClientSession) -> None:
        while not self._closing:
            if self._ws is None or self._ws.closed:
                break
            hb_timeout = self.heartbeat_timeout_seconds
            try:
                if hb_timeout is not None and hb_timeout > 0:
                    msg = await asyncio.wait_for(self._ws.receive(), timeout=hb_timeout)
                else:
                    msg = await self._ws.receive()
            except asyncio.CancelledError:
                return
            except asyncio.TimeoutError:
                # Engine.IO heartbeat timeout exceeded; close dead socket and reconnect
                break
            except Exception:
                break

            if msg.type == aiohttp.WSMsgType.TEXT:
                eio = decode_engineio(msg.data)
                if eio.packet_type == EngineIOPacketType.PING:
                    await self.send_pong(eio.data)
                elif eio.packet_type == EngineIOPacketType.CLOSE:
                    break
                elif eio.packet_type == EngineIOPacketType.MESSAGE:
                    sio = decode_socketio(eio.data)
                    if sio.packet_type == SocketIOPacketType.CONNECT_ERROR:
                        code = sio.data.get("data", {}).get("code") if isinstance(sio.data, dict) else None
                        if code in ("SESSION_CLOSED", "SESSION_INVALID"):
                            self._closing = True
                            self._connected = False
                            if self._on_disconnect:
                                self._on_disconnect()
                            await self._on_packet(sio)
                            return
                    await self._on_packet(sio)
            elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                break

        self._connected = False
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()
        self._ws = None
        logger.debug(
            format_diag('transport_stage', {
                "stage": "ws_disconnected",
                "transport_connected": self.connected,
                "exception_type": "Disconnect",
            }),
            extra={
                "stage": "ws_disconnected",
                "transport_connected": self.connected,
                "exception_type": "Disconnect",
            },
        )
        if self._on_disconnect:
            self._on_disconnect()

        if not self._closing and self._reconnect.enabled:
            await self._attempt_reconnect(http_session)
            if self._closing or self.connected:
                return
        if not self._closing and self._on_reconnect_exhausted is not None:
            try:
                result = self._on_reconnect_exhausted()
                if asyncio.iscoroutine(result):
                    await result
            except asyncio.CancelledError:
                return
            except Exception:
                return

    async def _attempt_reconnect(self, http_session: aiohttp.ClientSession) -> None:
        async with self._reconnect_lock:
            delay = self._reconnect.initial_delay
            while not self._closing and self._reconnect_attempts < self._reconnect.max_attempts:
                if self._auth_is_expired():
                    self._closing = True
                    return
                self._reconnect_attempts += 1
                try:
                    await asyncio.sleep(delay)
                except asyncio.CancelledError:
                    return
                if self._closing or self._auth_is_expired():
                    return
                try:
                    await self._open_and_handshake(http_session)
                    self._reader_task = asyncio.create_task(self._read_loop(http_session))
                    return
                except SessionExpiredError:
                    self._closing = True
                    return
                except asyncio.CancelledError:
                    return
                except Exception:
                    if self._ws is not None and not self._ws.closed:
                        await self._ws.close()
                    self._ws = None
                    delay = min(delay * 2.0, self._reconnect.max_delay)

    async def close(self) -> None:
        """Gracefully send Socket.IO DISCONNECT and close WebSocket (idempotent)."""
        self._closing = True
        self._connected = False
        current = asyncio.current_task()
        if self._reader_task is not None and self._reader_task is not current and not self._reader_task.done():
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
        self._reader_task = None
        if self._ws is not None and not self._ws.closed:
            try:
                sio_disc = encode_socketio(SocketIOPacketType.DISCONNECT)
                await self._ws.send_str(encode_engineio(EngineIOPacketType.MESSAGE, sio_disc))
            except Exception:
                pass
            await self._ws.close()
        self._ws = None
