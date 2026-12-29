"""Argument parser for msw-sdk CLI."""

from __future__ import annotations

import argparse
from pathlib import Path

from .. import __version__
from .context import default_session_file_value


def add_session_file_arg(parser: argparse.ArgumentParser, *, help_text: str | None = None) -> None:
    parser.add_argument(
        "--session-file",
        type=Path,
        default=None,
        help=help_text or f"Session JSON file path (default: {default_session_file_value()})",
    )


def add_timeout_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--timeout", type=float, default=None, help="Request timeout in seconds")


def build_parser() -> argparse.ArgumentParser:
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

    # auth
    auth = sub.add_parser("auth", help="Authentication and session identity commands", parents=[common])
    auth_sub = auth.add_subparsers(dest="auth_cmd", required=True)

    auth_login = auth_sub.add_parser("login", help="Login via SDK (optionally save session explicitly)", parents=[common])
    add_session_file_arg(auth_login)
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
    add_timeout_arg(auth_login)

    auth_status = auth_sub.add_parser("status", help="Show local session/auth status (no auto-restore)", parents=[common])
    add_session_file_arg(auth_status)
    auth_status.add_argument(
        "--live",
        action="store_true",
        help="Explicitly verify session by restoring it over network (read-only verification)",
    )
    auth_status.add_argument("--connect-role", default=None, help="Optional role to connect during --live verification")

    auth_logout = auth_sub.add_parser("logout", help="Explicitly logout using a saved session and wipe local memory state", parents=[common])
    add_session_file_arg(auth_logout)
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
    add_session_file_arg(session_save, help_text=f"Target session file path (default: {default_session_file_value()})")
    session_save.add_argument("--overwrite-session", action="store_true", help="Overwrite target explicitly")

    session_restore = session_sub.add_parser("restore", help="Explicitly restore and verify a saved session (network)", parents=[common])
    add_session_file_arg(session_restore)
    session_restore.add_argument("--connect", default=None, help="Optional role to connect after restore")

    session_inspect = session_sub.add_parser("inspect", help="Inspect local session file metadata (no secrets)", parents=[common])
    session_inspect.add_argument("path", nargs="?", type=Path, default=None, help="Session JSON file path (positional alternative)")
    add_session_file_arg(session_inspect)
    session_inspect.add_argument("--live", action="store_true", help="Explicitly verify restored session over network")
    session_inspect.add_argument("--connect", default=None, help="Optional role to connect during --live verification")

    # profile
    profile = sub.add_parser("profile", help="Profile read commands (network)", parents=[common])
    profile_sub = profile.add_subparsers(dest="profile_cmd")

    profile_show = profile_sub.add_parser("show", help="Fetch player profile (network)", parents=[common])
    profile_show.add_argument("--user-id", type=int, default=None, help="User ID (defaults to authenticated session user)")
    profile_show.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    profile_show.add_argument("--detailed", action="store_true", help="Show detailed profile sections")
    add_timeout_arg(profile_show)

    profile_inv = profile_sub.add_parser("inventory", help="Fetch user inventory/items (network)", parents=[common])
    profile_inv.add_argument("--user-id", type=int, default=None, help="User ID (optional)")
    profile_inv.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    add_timeout_arg(profile_inv)

    profile_eq = profile_sub.add_parser("equipment", help="Fetch equipment data (network, usually session-scoped)", parents=[common])
    profile_eq.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    add_timeout_arg(profile_eq)

    profile_talents = profile_sub.add_parser("talents", help="Fetch talents data (network)", parents=[common])
    profile_talents.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    add_timeout_arg(profile_talents)

    # default profile action
    profile.add_argument("--user-id", type=int, default=None, help="User ID for `msw-sdk profile`")
    profile.add_argument("--session-file", type=Path, default=None, help="Optional session file for authenticated access")
    profile.add_argument("--detailed", action="store_true", help="Show detailed profile sections")
    add_timeout_arg(profile)

    # info (offline)
    p_info = sub.add_parser("info", help="Show SDK version and offline protocol summary", parents=[common])
    p_info.add_argument("--root", type=Path, default=None, help="Protocol catalog root directory")

    # inspect (offline)
    p_inspect = sub.add_parser("inspect", help="Offline protocol inspection (no network or credentials required)", parents=[common])
    p_inspect.add_argument("--root", type=Path, default=None, help="Protocol catalog root directory")
    p_inspect.add_argument("--list-controllers", action="store_true", help="List controllers")
    p_inspect.add_argument("--search", type=str, default=None, help="Search controller names")
    p_inspect.add_argument("--role", type=str, default=None, help="Filter by role (main, chat, game, watcher, hint)")
    p_inspect.add_argument("--status", type=str, default=None, help="Filter by runtime status")
    p_inspect.add_argument("--controller", type=str, default=None, help="Show full schema/metadata for one controller")
    p_inspect.add_argument("--list-events", action="store_true", help="List typed, protocol, and synthetic events")
    p_inspect.add_argument("--frames", action="store_true", help="Summarize captured redacted runtime frames")

    return parser
