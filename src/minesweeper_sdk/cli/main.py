"""Official msw-sdk CLI entrypoint and dispatcher."""

from __future__ import annotations

import asyncio
import logging
import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..client import MinesweeperClient
from .commands.auth import cmd_auth_login, cmd_auth_logout, cmd_auth_status
from .commands.profile import (
    cmd_profile_equipment,
    cmd_profile_inventory,
    cmd_profile_show,
    cmd_profile_talents,
)
from .commands.protocol import cmd_info, cmd_inspect
from .commands.session import cmd_session_inspect, cmd_session_restore, cmd_session_save
from .context import configure_debug
from .errors import (
    EXIT_AUTH,
    EXIT_ERROR,
    EXIT_INTERRUPTED,
    EXIT_NETWORK,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_USAGE,
    CLIError,
    map_exception,
)
from .output import emit_error, emit_success
from .parser import build_parser

# Compatibility exports for existing tests/imports and monkeypatch points.
DEFAULT_SESSION_FILE = Path("~/.config/minesweeper-sdk/session.json")
__all__ = [
    "DEFAULT_SESSION_FILE",
    "EXIT_AUTH",
    "EXIT_ERROR",
    "EXIT_INTERRUPTED",
    "EXIT_NETWORK",
    "EXIT_NOT_FOUND",
    "EXIT_OK",
    "EXIT_USAGE",
    "CLIError",
    "MinesweeperClient",
    "build_parser",
    "main",
]

# Make this module callable so `from minesweeper_sdk.cli import main` remains usable
# even after Python binds the submodule to package attribute `main`.
class _CallableModule(types.ModuleType):
    def __call__(self, argv: Sequence[str] | None = None) -> int:  # pragma: no cover - import/compat shim
        return main(argv)

sys.modules[__name__].__class__ = _CallableModule



def _command_name(args: Any) -> str:
    parts = [getattr(args, "command", None)]
    if parts[0] == "auth":
        parts.append(getattr(args, "auth_cmd", None))
    elif parts[0] == "session":
        parts.append(getattr(args, "session_cmd", None))
    elif parts[0] == "profile":
        sub = getattr(args, "profile_cmd", None)
        parts.append(sub or "show")
    return ".".join([p for p in parts if p])


async def _dispatch(args: Any) -> dict[str, Any]:
    cmd = args.command
    if cmd == "auth":
        if args.auth_cmd == "login":
            return await cmd_auth_login(args)
        if args.auth_cmd == "status":
            # status is local by default; --live makes it explicit network verification.
            return await cmd_auth_status(args)
        if args.auth_cmd == "logout":
            return await cmd_auth_logout(args)
        raise CLIError(f"Unknown auth command: {args.auth_cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")

    if cmd == "session":
        if args.session_cmd == "save":
            return await cmd_session_save(args)
        if args.session_cmd == "restore":
            return await cmd_session_restore(args)
        if args.session_cmd == "inspect":
            if args.connect and not args.live:
                raise CLIError("--connect requires --live", exit_code=EXIT_USAGE, error_code="invalid_arguments")
            return await cmd_session_inspect(args)
        raise CLIError(f"Unknown session command: {args.session_cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")

    if cmd == "profile":
        sub = args.profile_cmd or "show"
        if sub == "show":
            # for default `profile`, args carries user_id/session_file/timeout/json
            return await cmd_profile_show(args)
        if sub == "inventory":
            return await cmd_profile_inventory(args)
        if sub == "equipment":
            return await cmd_profile_equipment(args)
        if sub == "talents":
            return await cmd_profile_talents(args)
        raise CLIError(f"Unknown profile command: {sub}", exit_code=EXIT_USAGE, error_code="unknown_command")

    if cmd == "info":
        return await cmd_info(args)

    if cmd == "inspect":
        return await cmd_inspect(args)

    raise CLIError(f"Unknown command: {cmd}", exit_code=EXIT_USAGE, error_code="unknown_command")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    argv_list = list(argv) if argv is not None else None
    try:
        args = parser.parse_args(argv_list)
    except SystemExit as exc:
        # argparse uses exit code 2 for usage errors; preserve.
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE

    configure_debug(bool(getattr(args, "debug", False)))
    as_json = bool(getattr(args, "json", False))
    command = _command_name(args)

    if not getattr(args, "command", None):
        if as_json:
            emit_error(
                "cli",
                "command is required",
                as_json=True,
                error_code="missing_command",
                exit_code=EXIT_USAGE,
                details={"usage": "msw-sdk [--json] <auth|session|profile|info|inspect> ..."},
            )
            return EXIT_USAGE
        parser.print_help()
        return EXIT_OK

    try:
        result = asyncio.run(_dispatch(args))
        emit_success(command, result, as_json=as_json)
        return EXIT_OK
    except KeyboardInterrupt:
        emit_error(command, "Interrupted", as_json=as_json, error_code="interrupted", exit_code=EXIT_INTERRUPTED)
        return EXIT_INTERRUPTED
    except BaseException as exc:
        message, error_code, exit_code, details = map_exception(exc)
        # Never leak secrets; our messages come from SDK/CLI. Avoid stack traces by default.
        emit_error(command, message, as_json=as_json, error_code=error_code, exit_code=exit_code, details=details)
        if bool(getattr(args, "debug", False)) and not isinstance(exc, (CLIError, KeyboardInterrupt)):
            logging.getLogger("msw_sdk.cli").debug("Unhandled CLI exception", exc_info=exc)
        return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
