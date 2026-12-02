"""Internal safe diagnostic formatting helpers.

Diagnostic log records must remain useful with default logging formatters that only
render ``%(message)s``. Structured fields are also passed via ``extra`` for
programmatic consumers. Never include secrets or raw payloads.
"""

from __future__ import annotations

from typing import Any

_SAFE_DIAG_KEYS = (
    "stage",
    "reason",
    "controller",
    "role",
    "req_id",
    "eio_type",
    "sio_type",
    "event_name",
    "handler_name",
    "elapsed_ms",
    "timeout_s",
    "request_sent",
    "transport_connected",
    "authorized",
    "pending_rpc_count",
    "pending_rpc_count_before",
    "pending_rpc_count_after",
    "exception_type",
)


def format_diag(event: str, fields: dict[str, Any]) -> str:
    parts = [event]
    for key in _SAFE_DIAG_KEYS:
        if key in fields and fields[key] is not None:
            parts.append(f"{key}={fields[key]!s}")
    # include any other safe-looking non-sensitive keys? no - keep strict allowlist
    return " ".join(parts)
