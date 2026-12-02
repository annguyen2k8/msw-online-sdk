"""Socket.IO protocol v5 packet codec."""

import json
import re
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from ..exceptions import ProtocolError

_ACK_RE = re.compile(r"^(\d+)(.*)$", re.DOTALL)


class SocketIOPacketType(IntEnum):
    CONNECT = 0
    DISCONNECT = 1
    EVENT = 2
    ACK = 3
    CONNECT_ERROR = 4
    BINARY_EVENT = 5
    BINARY_ACK = 6


@dataclass(frozen=True, slots=True)
class SocketIOPacket:
    """Decoded Socket.IO v5 packet."""

    packet_type: SocketIOPacketType
    namespace: str = "/"
    ack_id: int | None = None
    data: Any = None


def encode_socketio(
    packet_type: SocketIOPacketType,
    data: Any = None,
    *,
    namespace: str = "/",
    ack_id: int | None = None,
) -> str:
    """Encode a Socket.IO v5 packet (without Engine.IO prefix)."""
    parts = [str(int(packet_type))]
    if namespace and namespace != "/":
        parts.append(f"{namespace},")
    if ack_id is not None:
        parts.append(str(ack_id))
    if data is not None:
        parts.append(json.dumps(data, separators=(",", ":")))
    return "".join(parts)


def decode_socketio(raw: str) -> SocketIOPacket:
    """Decode a Socket.IO v5 packet payload (after Engine.IO MESSAGE prefix)."""
    if not raw:
        raise ProtocolError("Empty Socket.IO packet")
    try:
        ptype = SocketIOPacketType(int(raw[0]))
    except (ValueError, TypeError) as exc:
        raise ProtocolError(f"Unknown Socket.IO packet type: {raw[:4]!r}") from exc

    if ptype in (SocketIOPacketType.BINARY_EVENT, SocketIOPacketType.BINARY_ACK):
        raise ProtocolError("Binary Socket.IO packets are not supported (text frames only)")

    rest = raw[1:]
    namespace = "/"
    if rest.startswith("/"):
        comma_idx = rest.find(",")
        if comma_idx == -1:
            namespace = rest
            rest = ""
        else:
            namespace = rest[:comma_idx]
            rest = rest[comma_idx + 1 :]

    ack_id: int | None = None
    if ptype in (SocketIOPacketType.EVENT, SocketIOPacketType.ACK) and rest:
        m = _ACK_RE.match(rest)
        if m and m.group(1) and (not m.group(2) or m.group(2).startswith(("[", "{"))):
            ack_id = int(m.group(1))
            rest = m.group(2)

    data: Any = None
    if rest:
        try:
            data = json.loads(rest)
        except json.JSONDecodeError as exc:
            raise ProtocolError(f"Invalid Socket.IO JSON payload: {exc}") from exc

    return SocketIOPacket(packet_type=ptype, namespace=namespace, ack_id=ack_id, data=data)
