"""Shared CLI runtime context/helpers (no command logic)."""

from __future__ import annotations

import logging
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from ..auth.persistence import load_session_file
from .errors import EXIT_NOT_FOUND, EXIT_USAGE, CLIError

_SENSITIVE_KEY_PARTS = (
    "token",
    "password",
    "secret",
    "otp",
    "cookie",
    "authorization",
    "credential",
    "ticket",
)


def _main_module() -> Any:
    # Lazy import to preserve monkeypatch points on cli.main and avoid import cycles.
    mod = sys.modules.get("minesweeper_sdk.cli.main")
    if mod is not None:
        return mod
    main_mod = sys.modules.get("__main__")
    main_file = getattr(main_mod, "__file__", "") or ""
    if main_mod is not None and main_file.replace("\\", "/").endswith("minesweeper_sdk/cli/main.py"):
        return main_mod
    import importlib

    return importlib.import_module("minesweeper_sdk.cli.main")


def client_class() -> Any:
    return _main_module().MinesweeperClient


def expand_path(value: str | Path) -> Path:
    return Path(value).expanduser()


def default_session_file_value() -> Path:
    return Path(_main_module().DEFAULT_SESSION_FILE)


def default_session_path() -> Path:
    return expand_path(default_session_file_value())


def resolve_session_path(args: Any) -> Path:
    raw = getattr(args, "session_file", None)
    if raw is None:
        raw = getattr(args, "path", None)
    if raw is None:
        return default_session_path()
    return expand_path(raw)


def configure_debug(enabled: bool) -> None:
    if enabled:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            stream=sys.stderr,
        )


def is_sensitive_key(key: str) -> bool:
    k = key.lower()
    return any(part in k for part in _SENSITIVE_KEY_PARTS)


def json_ready(value: Any, *, key: str | None = None) -> Any:
    if key is not None and is_sensitive_key(key):
        if isinstance(value, bool):
            return value
        if value is None:
            return None
        return "[REDACTED]"
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value) and not isinstance(value, type):
        return json_ready(asdict(value))
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            ks = str(k)
            if is_sensitive_key(ks):
                redacted[ks] = "[REDACTED]" if not isinstance(v, bool) and v is not None else v
            else:
                redacted[ks] = json_ready(v, key=ks)
        return redacted
    if isinstance(value, (list, tuple, set)):
        return [json_ready(v) for v in value]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return json_ready(value.to_dict())
        except (AttributeError, TypeError, ValueError):
            return str(value)
    return str(value)


def session_info_payload(info: Any, *, session_file: Path | None = None) -> dict[str, Any]:
    raw = json_ready(info)
    data: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {"value": raw}
    if session_file is not None:
        data["session_file"] = str(session_file)
    return data


def session_file_metadata(path: Path) -> dict[str, Any]:
    stored = load_session_file(path)
    # Never expose token or device credential material.
    return {
        "session_file": str(path),
        "exists": True,
        "format_valid": True,
        "has_session_token": bool(stored._session_token),
        "device_id_present": bool(stored.device_id),
    }


def require_existing_session_file(path: Path) -> None:
    if not path.exists():
        raise CLIError(
            f"Session file not found: {path}",
            exit_code=EXIT_NOT_FOUND,
            error_code="session_not_found",
        )


def normalize_profile_payload(result: Any) -> Any:
    if result is None:
        return None
    if hasattr(result, "to_dict") and callable(result.to_dict):
        return result.to_dict()
    return result


def resolve_profile_session_path(
    args: Any,
    *,
    allow_default: bool = True,
) -> tuple[Path | None, str | None]:
    """Resolve session source for profile commands.

    Priority:
    1. explicit --session-file (must exist/parse; validated by caller/client)
    2. default session path only when it exists and caller allows default use
    3. no session source

    This does not restore/login/save/overwrite sessions.
    """
    explicit = getattr(args, "session_file", None)
    if explicit is not None:
        return expand_path(explicit), "session_file"
    if allow_default:
        default = default_session_path()
        if default.exists():
            return default, "default_session_file"
    return None, None


def profile_identity_error(*, session_path: Path | None, session_source: str | None) -> CLIError:
    if session_source == "default_session_file" and session_path is not None:
        return CLIError(
            "user_id could not be resolved from the default session file; pass --user-id or --session-file explicitly",
            exit_code=EXIT_USAGE,
            error_code="missing_user_id",
        )
    return CLIError(
        "user_id is required (pass --user-id or use --session-file for an authenticated session)",
        exit_code=EXIT_USAGE,
        error_code="missing_user_id",
    )


def resolved_identity_payload(
    *,
    explicit_user_id: int | None,
    session_path: Path | None,
    session_source: str | None,
) -> dict[str, Any]:
    return {
        "user_id_source": "user_id" if explicit_user_id is not None else session_source,
        "session_file": str(session_path) if session_path is not None else None,
        "session_source": session_source,
    }


async def with_client(
    *,
    session_file: Path | None,
    connect: bool = True,
    role: str = "main",
) -> Any:
    client_cls = client_class()
    if session_file is not None:
        require_existing_session_file(session_file)
        client = await client_cls.from_session_file(session_file)
    else:
        client = client_cls()
        await client.__aenter__()
        await client.authorize()
    if connect:
        await client.connect_role(role)
    return client
