"""WebSocket transport managing Engine.IO v4 + Socket.IO v5 lifecycle."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .._diagnostics import format_diag
from ..config import ReconnectConfig
from ..exceptions import ConnectionClosedError, ProtocolError, SessionExpiredError, TransportError
from .engineio import EngineIOHandshake, EngineIOPacketType, decode_engineio, encode_engineio
from .socketio import SocketIOPacket, SocketIOPacketType, decode_socketio, encode_socketio

PacketCallback = Callable[[SocketIOPacket], Awaitable[None]]
DisconnectCallback = Callable[[], None]
ErrorCallback = Callable[[str, Exception], None]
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
        on_error: ErrorCallback | None = None,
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
        self._on_error = on_error
        self._on_reconnect_exhausted = on_reconnect_exhausted

        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._handshake: EngineIOHandshake | None = None
        self._connected = False
        self._closing = False
        self._disconnect_notified = False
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
        self._disconnect_notified = False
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

    def _notify_disconnect_once(self, *, reason: str, exc: Exception | None = None) -> None:
        if self._disconnect_notified:
            return
        self._disconnect_notified = True
        if exc is not None and self._on_error is not None:
            try:
                self._on_error(reason, exc)
            except Exception:
                logger.exception("Transport error callback failed during cleanup")
        if self._on_disconnect is not None:
            try:
                self._on_disconnect()
            except Exception:
                logger.exception("Transport disconnect callback failed during cleanup")

    async def _read_loop(self, http_session: aiohttp.ClientSession) -> None:
        term_reason = "normal_close" if self._closing else "remote_disconnect"
        term_stage = "loop_exit"
        term_exc: Exception | None = None
        last_eio_type: str | None = None
        last_sio_type: str | None = None
        should_reconnect = False
        cancelled = False

        try:
            while not self._closing:
                if self._ws is None or self._ws.closed:
                    term_reason = "normal_close" if self._closing else "remote_disconnect"
                    term_stage = "ws_closed_check"
                    if not self._closing:
                        term_exc = ConnectionClosedError("WebSocket closed before receive")
                        should_reconnect = True
                    break

                last_eio_type = None
                last_sio_type = None
                hb_timeout = self.heartbeat_timeout_seconds
                try:
                    if hb_timeout is not None and hb_timeout > 0:
                        msg = await asyncio.wait_for(self._ws.receive(), timeout=hb_timeout)
                    else:
                        msg = await self._ws.receive()
                except asyncio.CancelledError:
                    cancelled = True
                    term_reason = "normal_close" if self._closing else "cancelled"
                    term_stage = "receive"
                    return
                except asyncio.TimeoutError:
                    term_reason = "remote_disconnect"
                    term_stage = "heartbeat_timeout"
                    term_exc = ConnectionClosedError("Engine.IO heartbeat timeout exceeded")
                    should_reconnect = True
                    break
                except Exception as exc:
                    term_reason = "normal_close" if self._closing else "remote_disconnect"
                    term_stage = "receive"
                    if not self._closing:
                        term_exc = exc if isinstance(exc, TransportError) else ConnectionClosedError(
                            f"WebSocket receive failed: {type(exc).__name__}"
                        )
                        should_reconnect = True
                    break

                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        eio = decode_engineio(msg.data)
                    except ProtocolError as exc:
                        term_reason = "protocol_error"
                        term_stage = "eio_decode"
                        term_exc = exc
                        should_reconnect = False
                        break
                    except Exception as exc:
                        term_reason = "unexpected_exception"
                        term_stage = "eio_decode"
                        term_exc = ProtocolError(f"Unexpected Engine.IO decode failure: {type(exc).__name__}")
                        should_reconnect = False
                        break

                    last_eio_type = eio.packet_type.name
                    if eio.packet_type == EngineIOPacketType.PING:
                        try:
                            await self.send_pong(eio.data)
                        except Exception as exc:
                            term_reason = "remote_disconnect"
                            term_stage = "send_pong"
                            term_exc = ConnectionClosedError(
                                f"Failed sending Engine.IO PONG: {type(exc).__name__}"
                            )
                            should_reconnect = not self._closing
                            break
                    elif eio.packet_type == EngineIOPacketType.CLOSE:
                        term_reason = "remote_disconnect"
                        term_stage = "eio_close"
                        term_exc = ConnectionClosedError("Server sent Engine.IO CLOSE")
                        should_reconnect = not self._closing
                        break
                    elif eio.packet_type == EngineIOPacketType.MESSAGE:
                        try:
                            sio = decode_socketio(eio.data)
                        except ProtocolError as exc:
                            term_reason = "protocol_error"
                            term_stage = "sio_decode"
                            term_exc = exc
                            should_reconnect = False
                            break
                        except Exception as exc:
                            term_reason = "unexpected_exception"
                            term_stage = "sio_decode"
                            term_exc = ProtocolError(f"Unexpected Socket.IO decode failure: {type(exc).__name__}")
                            should_reconnect = False
                            break

                        last_sio_type = sio.packet_type.name
                        if sio.packet_type == SocketIOPacketType.CONNECT_ERROR:
                            code = sio.data.get("data", {}).get("code") if isinstance(sio.data, dict) else None
                            if code in ("SESSION_CLOSED", "SESSION_INVALID"):
                                self._closing = True
                                term_reason = "remote_disconnect"
                                term_stage = "sio_connect_error"
                                term_exc = SessionExpiredError(f"Socket.IO connect_error: {code}")
                                should_reconnect = False
                                try:
                                    await self._on_packet(sio)
                                except Exception as exc:
                                    term_reason = "unexpected_exception"
                                    term_stage = "packet_dispatch"
                                    term_exc = exc
                                break

                        try:
                            await self._on_packet(sio)
                        except asyncio.CancelledError:
                            cancelled = True
                            term_reason = "normal_close" if self._closing else "cancelled"
                            term_stage = "packet_dispatch"
                            return
                        except Exception as exc:
                            term_reason = "unexpected_exception"
                            term_stage = "packet_dispatch"
                            term_exc = exc
                            should_reconnect = False
                            break
                elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    term_reason = "normal_close" if self._closing else "remote_disconnect"
                    term_stage = f"ws_{msg.type.name.lower()}"
                    if not self._closing:
                        term_exc = ConnectionClosedError(f"WebSocket closed ({msg.type.name})")
                        should_reconnect = True
                    break
                else:
                    term_reason = "protocol_error"
                    term_stage = "ws_frame_type"
                    term_exc = ProtocolError(f"Unexpected WebSocket frame type: {msg.type.name}")
                    should_reconnect = False
                    break
        except asyncio.CancelledError:
            cancelled = True
            term_reason = "normal_close" if self._closing else "cancelled"
            term_stage = "read_loop"
            return
        except Exception as exc:
            term_reason = "unexpected_exception"
            term_stage = "read_loop"
            term_exc = exc
            should_reconnect = False
        finally:
            self._connected = False
            if not self._closing and self._ws is not None:
                ws = self._ws
                self._ws = None
                if not ws.closed:
                    try:
                        await ws.close()
                    except Exception:
                        pass
            elif not self._closing:
                self._ws = None

            if self._closing and term_reason not in ("remote_disconnect", "protocol_error", "unexpected_exception"):
                term_reason = "normal_close"

            diag_fields = {
                "stage": term_stage,
                "reason": term_reason,
                "eio_type": last_eio_type,
                "sio_type": last_sio_type,
                "transport_connected": self.connected,
                "exception_type": type(term_exc).__name__ if term_exc is not None else "None",
            }
            if term_reason in ("protocol_error", "unexpected_exception"):
                logger.warning(format_diag("reader_terminated", diag_fields), extra=diag_fields)
            else:
                logger.debug(format_diag("reader_terminated", diag_fields), extra=diag_fields)

            self._notify_disconnect_once(reason=term_reason, exc=term_exc)

        if not cancelled and should_reconnect and not self._closing and self._reconnect.enabled:
            await self._attempt_reconnect(http_session)
            if self._closing or self.connected:
                return
        if not cancelled and not self._closing and self._on_reconnect_exhausted is not None:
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
        was_connected = self._connected or (self._ws is not None and not self._ws.closed)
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
            try:
                await self._ws.close()
            except Exception:
                pass
        self._ws = None
        if was_connected:
            self._notify_disconnect_once(reason="normal_close")
