"""Official msw-sdk CLI implementation."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from .. import __version__
from ..auth.persistence import load_session_file
from ..client import MinesweeperClient
from ..config import AuthConfig, ClientConfig
from ..exceptions import (
    AuthorizationError,
    ConfigError,
    MinesweeperSDKError,
    SessionExpiredError,
    TwoFactorRequiredError,
    ValidationError,
)

DEFAULT_SESSION_FILE = Path("~/.config/minesweeper-sdk/session.json")
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_NOT_FOUND = 5
EXIT_INTERRUPTED = 130


class CLIError(MinesweeperSDKError):
    """CLI-facing error with stable exit code and safe message."""

    def __init__(self, message: str, *, exit_code: int = EXIT_ERROR, error_code: str = "error") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.error_code = error_code


def _expand_path(value: str | Path) -> Path:
    return Path(value).expanduser()


def _default_session_path() -> Path:
    return _expand_path(DEFAULT_SESSION_FILE)


def _resolve_session_path(args: argparse.Namespace) -> Path:
    raw = getattr(args, "session_file", None)
    if raw is None:
        raw = getattr(args, "path", None)
    if raw is None:
        return _default_session_path()
    return _expand_path(raw)


def _configure_debug(enabled: bool) -> None:
    if enabled:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            stream=sys.stderr,
        )


_SENSITIVE_KEY_PARTS = (
    "token", "password", "secret", "otp", "cookie", "authorization", "credential", "ticket"
)


def _is_sensitive_key(key: str) -> bool:
    k = key.lower()
    return any(part in k for part in _SENSITIVE_KEY_PARTS)


def _json_ready(value: Any, *, key: str | None = None) -> Any:
    if key is not None and _is_sensitive_key(key):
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
        return _json_ready(asdict(value))
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            ks = str(k)
            if _is_sensitive_key(ks):
                redacted[ks] = "[REDACTED]" if not isinstance(v, bool) and v is not None else v
            else:
                redacted[ks] = _json_ready(v, key=ks)
        return redacted
    if isinstance(value, (list, tuple, set)):
        return [_json_ready(v) for v in value]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return _json_ready(value.to_dict())
        except (AttributeError, TypeError, ValueError):
            return str(value)
    return str(value)


def _emit_success(command: str, data: Any, *, as_json: bool) -> None:
    payload = {"ok": True, "command": command, "data": _json_ready(data)}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    _emit_human(data)


def _emit_error(
    command: str,
    message: str,
    *,
    as_json: bool,
    error_code: str = "error",
    exit_code: int = EXIT_ERROR,
    details: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "ok": False,
        "command": command,
        "error": {
            "code": error_code,
            "message": message,
            "exit_code": exit_code,
        },
    }
    if details:
        payload["error"]["details"] = _json_ready(details)
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Error: {message}", file=sys.stderr)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _format_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _summarize_value(value: Any) -> str:
    if isinstance(value, dict):
        return f"object[{len(value)}]"
    if isinstance(value, list):
        return f"list[{len(value)}]"
    return _format_scalar(value)


def _render_human(value: Any, *, indent: int = 0, key: str | None = None) -> list[str]:
    prefix = "  " * indent
    label = f"{key}: " if key is not None else ""
    if isinstance(value, dict):
        lines: list[str] = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
        child_prefix = prefix if key is None else prefix + "  "
        if not value:
            lines.append(f"{child_prefix}(empty)")
            return lines
        for k, v in value.items():
            if isinstance(v, dict):
                if not v:
                    lines.append(f"{child_prefix}{k}: {{}}")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    lines.extend(_render_human(v, indent=indent + (2 if key is not None else 1)))
            elif isinstance(v, list):
                if not v:
                    lines.append(f"{child_prefix}{k}: []")
                elif all(_is_scalar(x) for x in v):
                    rendered = ", ".join(_format_scalar(_json_ready(x)) for x in v)
                    lines.append(f"{child_prefix}{k}: [{rendered}]")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    for i, item in enumerate(v):
                        if _is_scalar(item):
                            lines.append(f"{child_prefix}  - {_format_scalar(_json_ready(item))}")
                        elif isinstance(item, dict):
                            lines.append(f"{child_prefix}  - [{i}]")
                            lines.extend(_render_human(_json_ready(item), indent=indent + (3 if key is not None else 2)))
                        elif isinstance(item, list):
                            lines.append(f"{child_prefix}  - [{i}] {_summarize_value(_json_ready(item))}")
                            lines.extend(_render_human(_json_ready(item), indent=indent + (3 if key is not None else 2)))
                        else:
                            lines.append(f"{child_prefix}  - {_format_scalar(_json_ready(item))}")
            else:
                lines.append(f"{child_prefix}{k}: {_format_scalar(_json_ready(v))}")
        return lines
    if isinstance(value, list):
        lines = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
            child_prefix = prefix + "  "
        else:
            child_prefix = prefix
        if not value:
            lines.append(f"{child_prefix}[]")
            return lines
        for i, item in enumerate(value):
            if _is_scalar(item):
                lines.append(f"{child_prefix}- {_format_scalar(_json_ready(item))}")
            elif isinstance(item, dict):
                lines.append(f"{child_prefix}- [{i}]")
                lines.extend(_render_human(_json_ready(item), indent=len(child_prefix)//2 + 1))
            else:
                lines.append(f"{child_prefix}- {_summarize_value(_json_ready(item))}")
        return lines
    return [f"{prefix}{label}{_format_scalar(_json_ready(value))}"]


def _emit_human(data: Any) -> None:
    if data is None:
        return
    rendered = _json_ready(data)
    if isinstance(rendered, str):
        print(rendered)
        return
    if isinstance(rendered, (dict, list)):
        for line in _render_human(rendered):
            print(line)
        return
    print(_format_scalar(rendered))


def _session_info_payload(info: Any, *, session_file: Path | None = None) -> dict[str, Any]:
    data = _json_ready(info)
    if session_file is not None:
        data["session_file"] = str(session_file)
    return data


def _session_file_metadata(path: Path) -> dict[str, Any]:
    stored = load_session_file(path)
    # Never expose token or device credential material.
    return {
        "session_file": str(path),
        "exists": True,
        "format_valid": True,
        "has_session_token": bool(stored._session_token),
        "device_id_present": bool(stored.device_id),
    }


def _require_existing_session_file(path: Path) -> None:
    if not path.exists():
        raise CLIError(
            f"Session file not found: {path}",
            exit_code=EXIT_NOT_FOUND,
            error_code="session_not_found",
        )


def _normalize_profile_payload(result: Any) -> Any:
    if result is None:
        return None
    if hasattr(result, "to_dict") and callable(result.to_dict):
        return result.to_dict()
    return result


async def _cmd_auth_login(args: argparse.Namespace) -> dict[str, Any]:
    session_path = _resolve_session_path(args)
    save_session = bool(args.save_session) and not bool(getattr(args, 'no_save_session', False))
    if args.overwrite_session and not save_session:
        raise CLIError("--overwrite-session requires --save-session", exit_code=EXIT_USAGE, error_code="invalid_arguments")
    if save_session and session_path.exists() and not args.overwrite_session:
        raise CLIError(
            f"Session file already exists: {session_path} (use --overwrite-session to replace explicitly)",
            exit_code=EXIT_USAGE,
            error_code="session_exists",
        )

    device_id = args.device_id
    cfg = ClientConfig(auth=AuthConfig(device_id=device_id)) if device_id else ClientConfig()

    async with MinesweeperClient(cfg) as client:
        await client.authorize()
        username = args.username.strip() if args.username else (await asyncio.to_thread(input, "Username or email: ")).strip()
        if not username:
            raise CLIError("username must not be empty", exit_code=EXIT_USAGE, error_code="invalid_input")

        if args.password_stdin:
            password = (await asyncio.to_thread(sys.stdin.read)).rstrip("\n")
        else:
            password = await asyncio.to_thread(getpass.getpass, "Password (hidden): ")
        if not password:
            raise CLIError("password must not be empty", exit_code=EXIT_USAGE, error_code="invalid_input")

        try:
            try:
                info = await client.auth.login(username, password, timeout=args.timeout)
            except TwoFactorRequiredError as exc:
                otp_code = args.otp_code
                if otp_code is None:
                    if not sys.stdin.isatty():
                        raise CLIError(
                            "2FA required but no --otp-code provided in non-interactive mode",
                            exit_code=EXIT_USAGE,
                            error_code="otp_required",
                        ) from exc
                    target = exc.challenge.email or "your registered email"
                    print(
                        f"Two-factor authentication required (purpose={exc.challenge.purpose}, target={target}).",
                        file=sys.stderr,
                    )
                    otp_code = await asyncio.to_thread(getpass.getpass, "Enter 2FA code (hidden): ")
                info = await client.auth.complete_2fa(otp_code, timeout=args.timeout)
        finally:
            password = ""
            otp_code = None

        out = _session_info_payload(info, session_file=session_path if save_session else None)
        if save_session:
            save_path = client.auth.save_session(session_path)
            out["session_file"] = str(save_path)
            out["saved"] = True
        else:
            out["saved"] = False
            out["session_file"] = None
            out["note"] = "Session was not saved. Use --save-session to persist explicitly."
        return out


async def _cmd_auth_status(args: argparse.Namespace) -> dict[str, Any]:
    session_path = _resolve_session_path(args)
    if args.live:
        _require_existing_session_file(session_path)
        client = await MinesweeperClient.from_session_file(session_path)
        try:
            if args.connect_role:
                await client.connect_role(args.connect_role)
            info = client.auth.get_session_info()
            data = _session_info_payload(info, session_file=session_path)
            data["live_verified"] = True
            return data
        finally:
            await client.close()

    # Local-only status: do not contact network or claim token validity.
    if session_path.exists():
        meta = _session_file_metadata(session_path)
        meta.update({
            "active": None,
            "authenticated": None,
            "guest": None,
            "live_verified": False,
            "note": "Local session file present; use --live to verify over network.",
        })
        return meta
    return {
        "session_file": str(session_path),
        "exists": False,
        "active": False,
        "authenticated": False,
        "guest": False,
        "live_verified": False,
        "note": "No local session file. Run `msw-sdk auth login` to authenticate explicitly.",
    }


async def _cmd_auth_logout(args: argparse.Namespace) -> dict[str, Any]:
    session_path = _resolve_session_path(args)
    _require_existing_session_file(session_path)

    remote_logout = False
    remote_error = None
    try:
        client = await MinesweeperClient.from_session_file(session_path)
        try:
            await client.connect_role("main")
            await client.auth.logout()
            remote_logout = True
        finally:
            await client.close()
    except MinesweeperSDKError as exc:
        # Session may already be invalid/expired; local cleanup can still be explicit.
        remote_error = str(exc)

    deleted = False
    if args.delete_session_file:
        session_path.unlink(missing_ok=True)
        deleted = not session_path.exists()

    if not remote_logout and not deleted:
        raise CLIError(
            f"Logout could not be completed remotely: {remote_error or 'unknown error'}",
            exit_code=EXIT_AUTH,
            error_code="logout_failed",
        )

    return {
        "session_file": str(session_path),
        "logged_out": remote_logout or deleted,
        "remote_logout": remote_logout,
        "remote_error": remote_error,
        "session_file_deleted": deleted,
        "authenticated": False,
    }


async def _cmd_session_save(args: argparse.Namespace) -> dict[str, Any]:
    src = args.source_opt or args.source
    if src is None:
        raise CLIError("session save requires a source path", exit_code=EXIT_USAGE, error_code="missing_source")
    source = _expand_path(src)
    target = _resolve_session_path(args)
    _require_existing_session_file(source)
    stored = load_session_file(source)
    if source.resolve() == target.resolve():
        meta = _session_file_metadata(target)
        meta["saved_from"] = str(source)
        meta["saved"] = False
        meta["note"] = "Source and target are the same file; no write performed."
        return meta
    if target.exists() and not args.overwrite_session:
        raise CLIError(
            f"Session file already exists: {target} (use --overwrite-session to replace explicitly)",
            exit_code=EXIT_USAGE,
            error_code="session_exists",
        )

    # Explicit save: reuse SDK persistence helper (validates and enforces 0600).
    from ..auth.persistence import save_session_file

    save_session_file(target, device_id=stored.device_id, session_token=stored._session_token)
    meta = _session_file_metadata(target)
    meta["saved_from"] = str(source)
    meta["saved"] = True
    return meta


async def _cmd_session_restore(args: argparse.Namespace) -> dict[str, Any]:
    session_path = _resolve_session_path(args)
    _require_existing_session_file(session_path)
    client = await MinesweeperClient.from_session_file(session_path)
    try:
        if args.connect:
            await client.connect_role(args.connect)
        info = client.auth.get_session_info()
        data = _session_info_payload(info, session_file=session_path)
        data["restored"] = True
        data["connected_role"] = args.connect
        return data
    finally:
        await client.close()


async def _cmd_session_inspect(args: argparse.Namespace) -> dict[str, Any]:
    session_path = _resolve_session_path(args)
    _require_existing_session_file(session_path)
    data = _session_file_metadata(session_path)
    if args.live:
        client = await MinesweeperClient.from_session_file(session_path)
        try:
            if args.connect:
                await client.connect_role(args.connect)
            data["session_info"] = _session_info_payload(client.auth.get_session_info())
            data["live_verified"] = True
        finally:
            await client.close()
    else:
        data["live_verified"] = False
        data["note"] = "Local inspection only; no network call performed."
    return data


def _resolve_profile_session_path(
    args: argparse.Namespace,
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
        return _expand_path(explicit), "session_file"
    if allow_default:
        default = _default_session_path()
        if default.exists():
            return default, "default_session_file"
    return None, None


async def _with_client(
    *,
    session_file: Path | None,
    connect: bool = True,
    role: str = "main",
) -> MinesweeperClient:
    if session_file is not None:
        _require_existing_session_file(session_file)
        client = await MinesweeperClient.from_session_file(session_file)
    else:
        client = MinesweeperClient()
        await client.__aenter__()
        await client.authorize()
    if connect:
        await client.connect_role(role)
    return client


def _profile_identity_error(*, session_path: Path | None, session_source: str | None) -> CLIError:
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


def _resolved_identity_payload(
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


async def _cmd_profile_show(args: argparse.Namespace) -> dict[str, Any]:
    explicit_user_id = args.user_id
    session_path, session_source = _resolve_profile_session_path(
        args,
        allow_default=explicit_user_id is None,
    )
    if explicit_user_id is None and session_path is None:
        raise _profile_identity_error(session_path=session_path, session_source=session_source)

    client = await _with_client(session_file=session_path, connect=True)
    try:
        user_id = explicit_user_id
        if user_id is None:
            info = client.auth.get_session_info()
            user_id = info.user_id
        if user_id is None:
            raise _profile_identity_error(session_path=session_path, session_source=session_source)
        profile = await client.player.get_profile(int(user_id), timeout=args.timeout)
        if profile is None:
            raise CLIError(
                f"Player profile not found for user_id={user_id}",
                exit_code=EXIT_NOT_FOUND,
                error_code="profile_not_found",
            )
        data = _resolved_identity_payload(
            explicit_user_id=explicit_user_id,
            session_path=session_path,
            session_source=session_source,
        )
        data.update({
            "user_id": int(user_id),
            "profile": _normalize_profile_payload(profile),
        })
        return data
    finally:
        await client.close()


async def _cmd_profile_inventory(args: argparse.Namespace) -> dict[str, Any]:
    explicit_user_id = getattr(args, "user_id", None)
    session_path, session_source = _resolve_profile_session_path(
        args,
        allow_default=explicit_user_id is None,
    )
    if explicit_user_id is None and session_path is None:
        raise _profile_identity_error(session_path=session_path, session_source=session_source)

    client = await _with_client(session_file=session_path, connect=True)
    try:
        user_id = explicit_user_id
        if user_id is None:
            user_id = client.auth.get_session_info().user_id
        if user_id is None:
            raise _profile_identity_error(session_path=session_path, session_source=session_source)
        inv = await client.equipment.get_user_items(user_id, timeout=args.timeout)
        data = _resolved_identity_payload(
            explicit_user_id=explicit_user_id,
            session_path=session_path,
            session_source=session_source,
        )
        data.update({
            "user_id": int(user_id),
            "inventory": _normalize_profile_payload(inv),
        })
        return data
    finally:
        await client.close()


async def _cmd_profile_equipment(args: argparse.Namespace) -> dict[str, Any]:
    session_path, session_source = _resolve_profile_session_path(args, allow_default=True)
    client = await _with_client(session_file=session_path, connect=True)
    try:
        eq = await client.equipment.get_equipment_data(timeout=args.timeout)
        data = _resolved_identity_payload(
            explicit_user_id=None,
            session_path=session_path,
            session_source=session_source,
        )
        data["equipment"] = _normalize_profile_payload(eq)
        return data
    finally:
        await client.close()


async def _cmd_profile_talents(args: argparse.Namespace) -> dict[str, Any]:
    session_path, session_source = _resolve_profile_session_path(args, allow_default=True)
    client = await _with_client(session_file=session_path, connect=True)
    try:
        talents = await client.equipment.get_talents_data(timeout=args.timeout)
        data = _resolved_identity_payload(
            explicit_user_id=None,
            session_path=session_path,
            session_source=session_source,
        )
        data["talents"] = _normalize_profile_payload(talents)
        return data
    finally:
        await client.close()


def _add_session_file_arg(parser: argparse.ArgumentParser, *, help_text: str | None = None) -> None:
    parser.add_argument(
        "--session-file",
        type=Path,
        default=None,
        help=help_text or f"Session JSON file path (default: {DEFAULT_SESSION_FILE})",
    )


def _add_json_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")


def _add_timeout_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--timeout", type=float, default=None, help="Request timeout in seconds")


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    common.add_argument("--debug", action="store_true", help="Enable sanitized debug logging to stderr")

    parser = argparse.ArgumentParser(
        prog="msw-sdk",
        description="Official Minesweeper Online SDK CLI",
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=f"msw-sdk {__version__}")
    sub = parser.add_subparsers(dest="command")

    # Group-level help is handled manually for no-arg UX.
    # Subcommand groups still require a subcommand.


    # auth
    auth = sub.add_parser("auth", help="Authentication and session identity commands", parents=[common])
    auth_sub = auth.add_subparsers(dest="auth_cmd", required=True)

    auth_login = auth_sub.add_parser("login", help="Login via SDK (optionally save session explicitly)", parents=[common])
    _add_session_file_arg(auth_login)
    auth_login.add_argument("--username", help="Username or email (prompted if omitted)")
    auth_login.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read password from stdin (no echo). Use for non-interactive environments.",
    )
    auth_login.add_argument("--otp-code", help="2FA code for non-interactive flows (prompted when interactive)")
    auth_login.add_argument("--device-id", help="Explicit 7-char device id (optional)")
    auth_login.add_argument(
        "--save-session",
        action="store_true",
        help="Explicitly save session credentials to --session-file after successful login",
    )
    auth_login.add_argument(
        "--overwrite-session",
        action="store_true",
        help="Overwrite existing session file explicitly (requires --save-session)",
    )
    auth_login.add_argument(
        "--no-save-session",
        action="store_true",
        help="Do not save session (default behavior; explicit opt-out)",
    )
    _add_timeout_arg(auth_login)

    auth_status = auth_sub.add_parser("status", help="Show local session/auth status (no auto-restore)", parents=[common])
    _add_session_file_arg(auth_status)
    auth_status.add_argument(
        "--live",
        action="store_true",
        help="Explicitly verify session by restoring it over network (read-only verification)",
    )
    auth_status.add_argument("--connect-role", default=None, help="Optional role to connect during --live verification")

    auth_logout = auth_sub.add_parser("logout", help="Explicitly logout using a saved session and wipe local memory state", parents=[common])
    _add_session_file_arg(auth_logout)
    auth_logout.add_argument(
        "--delete-session-file",
        action="store_true",
        help="Delete local session file after explicit logout",
    )

    # session
    session = sub.add_parser("session", help="Explicit session file management", parents=[common])
    session_sub = session.add_subparsers(dest="session_cmd")
    session_sub.required = True

    session_save = session_sub.add_parser("save", help="Explicitly validate/copy a session file to target path", parents=[common])
    session_save.add_argument("source", nargs="?", type=Path, default=None, help="Source session JSON file to validate and copy")
    session_save.add_argument("--source", dest="source_opt", type=Path, default=None, help="Source session JSON file (alternative to positional)")
    _add_session_file_arg(session_save, help_text=f"Target session file path (default: {DEFAULT_SESSION_FILE})")
    session_save.add_argument("--overwrite-session", action="store_true", help="Overwrite target explicitly")

    session_restore = session_sub.add_parser("restore", help="Explicitly restore and verify a saved session (network)", parents=[common])
    _add_session_file_arg(session_restore)
    session_restore.add_argument("--connect", default=None, help="Optional role to connect after restore")

    session_inspect = session_sub.add_parser("inspect", help="Inspect local session file metadata (no secrets)", parents=[common])
    session_inspect.add_argument("path", nargs="?", type=Path, default=None, help="Session JSON file path (positional alternative)")
    _add_session_file_arg(session_inspect)
    session_inspect.add_argument("--live", action="store_true", help="Explicitly verify restored session over network")
    session_inspect.add_argument("--connect", default=None, help="Optional role to connect during --live verification")

    # profile
    profile = sub.add_parser("profile", help="Profile read commands (network)", parents=[common])
    profile_sub = profile.add_subparsers(dest="profile_cmd")

    profile_show = profile_sub.add_parser("show", help="Fetch player profile (network)", parents=[common])
    profile_show.add_argument("--user-id", type=int, default=None, help="User ID (defaults to authenticated session user)")
    profile_show.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    _add_timeout_arg(profile_show)

    profile_inv = profile_sub.add_parser("inventory", help="Fetch user inventory/items (network)", parents=[common])
    profile_inv.add_argument("--user-id", type=int, default=None, help="User ID (optional)")
    profile_inv.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    _add_timeout_arg(profile_inv)

    profile_eq = profile_sub.add_parser("equipment", help="Fetch equipment data (network, usually session-scoped)", parents=[common])
    profile_eq.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    _add_timeout_arg(profile_eq)

    profile_talents = profile_sub.add_parser("talents", help="Fetch talents data (network)", parents=[common])
    profile_talents.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    _add_timeout_arg(profile_talents)

    # default profile action
    profile.add_argument("--user-id", type=int, default=None, help="User ID for `msw-sdk profile`")
    profile.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    _add_timeout_arg(profile)

    return parser


def _command_name(args: argparse.Namespace) -> str:
    parts = [getattr(args, "command", None)]
    if parts[0] == "auth":
        parts.append(getattr(args, "auth_cmd", None))
    elif parts[0] == "session":
        parts.append(getattr(args, "session_cmd", None))
    elif parts[0] == "profile":
        sub = getattr(args, "profile_cmd", None)
        parts.append(sub or "show")
    return ".".join([p for p in parts if p])


async def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    cmd = args.command
    if cmd == "auth":
        if args.auth_cmd == "login":
            return await _cmd_auth_login(args)
        if args.auth_cmd == "status":
            # status is local by default; --live makes it explicit network verification.
            return await _cmd_auth_status(args)
        if args.auth_cmd == "logout":
            return await _cmd_auth_logout(args)
        raise CLIError(f"Unknown auth command: {args.auth_cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")

    if cmd == "session":
        if args.session_cmd == "save":
            return await _cmd_session_save(args)
        if args.session_cmd == "restore":
            return await _cmd_session_restore(args)
        if args.session_cmd == "inspect":
            if args.connect and not args.live:
                raise CLIError("--connect requires --live", exit_code=EXIT_USAGE, error_code="invalid_arguments")
            return await _cmd_session_inspect(args)
        raise CLIError(f"Unknown session command: {args.session_cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")

    if cmd == "profile":
        sub = args.profile_cmd or "show"
        if sub == "show":
            # for default `profile`, args carries user_id/session_file/timeout/json
            return await _cmd_profile_show(args)
        if sub == "inventory":
            return await _cmd_profile_inventory(args)
        if sub == "equipment":
            return await _cmd_profile_equipment(args)
        if sub == "talents":
            return await _cmd_profile_talents(args)
        raise CLIError(f"Unknown profile command: {sub}", exit_code=EXIT_USAGE, error_code="unknown_command")

    raise CLIError(f"Unknown command: {cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")


def _map_exception(exc: BaseException) -> tuple[str, str, int, dict[str, Any] | None]:
    if isinstance(exc, CLIError):
        return str(exc), exc.error_code, exc.exit_code, None
    if isinstance(exc, SessionExpiredError):
        return str(exc), "session_expired", EXIT_AUTH, None
    if isinstance(exc, AuthorizationError):
        return str(exc), "authorization_error", EXIT_AUTH, None
    if isinstance(exc, TwoFactorRequiredError):
        return "Two-factor authentication required", "two_factor_required", EXIT_AUTH, {
            "purpose": getattr(exc.challenge, "purpose", None),
            "has_challenge": exc.challenge is not None,
        }
    if isinstance(exc, (ConfigError, ValidationError, ValueError)):
        return str(exc), "invalid_input", EXIT_USAGE, None
    if isinstance(exc, FileNotFoundError):
        return str(exc), "not_found", EXIT_NOT_FOUND, None
    if isinstance(exc, MinesweeperSDKError):
        # Network/transport/protocol errors fall here unless more specific.
        name = exc.__class__.__name__
        code = "network_error" if "Transport" in name or "Connection" in name or "Timeout" in name else "sdk_error"
        exit_code = EXIT_NETWORK if code == "network_error" else EXIT_ERROR
        return str(exc), code, exit_code, {"type": name}
    return str(exc) or exc.__class__.__name__, "unexpected_error", EXIT_ERROR, {"type": exc.__class__.__name__}


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    argv_list = list(argv) if argv is not None else None
    try:
        args = parser.parse_args(argv_list)
    except SystemExit as exc:
        # argparse uses exit code 2 for usage errors; preserve.
        code = exc.code if isinstance(exc.code, int) else EXIT_USAGE
        return code

    _configure_debug(bool(getattr(args, "debug", False)))
    as_json = bool(getattr(args, "json", False))
    command = _command_name(args)

    if not getattr(args, "command", None):
        if as_json:
            _emit_error(
                "cli",
                "command is required",
                as_json=True,
                error_code="missing_command",
                exit_code=EXIT_USAGE,
                details={"usage": "msw-sdk [--json] <auth|session|profile> ..."},
            )
            return EXIT_USAGE
        parser.print_help()
        return EXIT_OK

    try:
        result = asyncio.run(_dispatch(args))
        _emit_success(command, result, as_json=as_json)
        return EXIT_OK
    except KeyboardInterrupt:
        _emit_error(command, "Interrupted", as_json=as_json, error_code="interrupted", exit_code=EXIT_INTERRUPTED)
        return EXIT_INTERRUPTED
    except BaseException as exc:
        message, error_code, exit_code, details = _map_exception(exc)
        # Never leak secrets; our messages come from SDK/CLI. Avoid stack traces by default.
        _emit_error(command, message, as_json=as_json, error_code=error_code, exit_code=exit_code, details=details)
        if bool(getattr(args, "debug", False)) and not isinstance(exc, (CLIError, MinesweeperSDKError, ValueError, FileNotFoundError, KeyboardInterrupt)):
            logging.getLogger("msw_sdk.cli").debug("Unhandled CLI exception", exc_info=exc)
        return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
