"""RPC wire request builder."""

from typing import Any


def build_rpc_wire_payload(
    controller: str,
    params: Any,
    req_id: int,
    client_version: int,
) -> list[Any]:
    """Build the 4-element tuple for Socket.IO 'request' event."""
    return [controller, params, req_id, client_version]
