"""Engine.IO v4 packet codec (text frames only, verified protocol)."""

import json
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from ..exceptions import ProtocolError


class EngineIOPacketType(IntEnum):
    OPEN = 0
    CLOSE = 1
    PING = 2
    PONG = 3
    MESSAGE = 4
    UPGRADE = 5
    NOOP = 6


@dataclass(frozen=True, slots=True)
class EngineIOHandshake:
    """Parsed Engine.IO v4 OPEN handshake packet."""

    sid: str
    upgrades: list[str]
    ping_interval_ms: int
    ping_timeout_ms: int
    max_payload: int

    def __repr__(self) -> str:
        return (
            f"EngineIOHandshake(sid='<REDACTED>', upgrades={self.upgrades!r}, "
            f"ping_interval_ms={self.ping_interval_ms}, ping_timeout_ms={self.ping_timeout_ms})"
        )


@dataclass(frozen=True, slots=True)
class EngineIOPacket:
    """Decoded Engine.IO v4 packet."""

    packet_type: EngineIOPacketType
    data: str = ""
    handshake: EngineIOHandshake | None = None


def encode_engineio(packet_type: EngineIOPacketType, data: str = "") -> str:
    """Encode an Engine.IO v4 text packet."""
    return f"{int(packet_type)}{data}"


def decode_engineio(raw: str) -> EngineIOPacket:
    """Decode an Engine.IO v4 text packet."""
    if not raw:
        raise ProtocolError("Empty Engine.IO packet")
    try:
        ptype = EngineIOPacketType(int(raw[0]))
    except (ValueError, TypeError) as exc:
        raise ProtocolError(f"Unknown Engine.IO packet type: {raw[:4]!r}") from exc

    body = raw[1:]
    handshake = None
    if ptype == EngineIOPacketType.OPEN:
        try:
            obj: dict[str, Any] = json.loads(body)
            handshake = EngineIOHandshake(
                sid=str(obj.get("sid", "")),
                upgrades=list(obj.get("upgrades", [])),
                ping_interval_ms=int(obj.get("pingInterval", 4000)),
                ping_timeout_ms=int(obj.get("pingTimeout", 10000)),
                max_payload=int(obj.get("maxPayload", 1000000)),
            )
        except Exception as exc:
            raise ProtocolError(f"Malformed Engine.IO OPEN handshake: {exc}") from exc

    return EngineIOPacket(packet_type=ptype, data=body, handshake=handshake)
