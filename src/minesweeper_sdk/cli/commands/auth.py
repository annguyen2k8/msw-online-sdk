"""Auth/session-identity CLI command handlers."""

from __future__ import annotations

import asyncio
import getpass
import sys
from typing import Any

from ...config import AuthConfig, ClientConfig
from ...exceptions import MinesweeperSDKError, TwoFactorRequiredError
from ..context import (
    require_existing_session_file,
    resolve_session_path,
    session_file_metadata,
    session_info_payload,
)
from ..errors import EXIT_AUTH, EXIT_USAGE, CLIError


def _main_module():
    import importlib
    import sys

    mod = sys.modules.get("minesweeper_sdk.cli.main")
    if mod is not None:
        return mod
    main_mod = sys.modules.get("__main__")
    main_file = getattr(main_mod, "__file__", "") or ""
    if main_mod is not None and main_file.replace("\\", "/").endswith("minesweeper_sdk/cli/main.py"):
        return main_mod
    return importlib.import_module("minesweeper_sdk.cli.main")


def _client_class():
    return _main_module().MinesweeperClient


async def cmd_auth_login(args: Any) -> dict[str, Any]:
    session_path = resolve_session_path(args)
    save_session = bool(args.save_session) and not bool(getattr(args, "no_save_session", False))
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
    MinesweeperClient = _client_class()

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

        otp_code = None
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

        out = session_info_payload(info, session_file=session_path if save_session else None)
        if save_session:
            save_path = client.auth.save_session(session_path)
            out["session_file"] = str(save_path)
            out["saved"] = True
        else:
            out["saved"] = False
            out["session_file"] = None
            out["note"] = "Session was not saved. Use --save-session to persist explicitly."
        return out


async def cmd_auth_status(args: Any) -> dict[str, Any]:
    session_path = resolve_session_path(args)
    if args.live:
        require_existing_session_file(session_path)
        MinesweeperClient = _client_class()
        client = await MinesweeperClient.from_session_file(session_path)
        try:
            if args.connect_role:
                await client.connect_role(args.connect_role)
            info = client.auth.get_session_info()
            data = session_info_payload(info, session_file=session_path)
            data["live_verified"] = True
            return data
        finally:
            await client.close()

    # Local-only status: do not contact network or claim token validity.
    if session_path.exists():
        meta = session_file_metadata(session_path)
        meta.update(
            {
                "active": None,
                "authenticated": None,
                "guest": None,
                "live_verified": False,
                "note": "Local session file present; use --live to verify over network.",
            }
        )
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


async def cmd_auth_logout(args: Any) -> dict[str, Any]:
    session_path = resolve_session_path(args)
    require_existing_session_file(session_path)

    remote_logout = False
    remote_error = None
    try:
        MinesweeperClient = _client_class()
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
