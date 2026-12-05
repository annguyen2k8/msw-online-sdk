"""Session file management CLI command handlers."""

from __future__ import annotations

from typing import Any

from ...auth.persistence import load_session_file
from ..context import (
    expand_path,
    require_existing_session_file,
    resolve_session_path,
    session_file_metadata,
    session_info_payload,
)
from ..errors import EXIT_USAGE, CLIError


def _main_module():
    from .. import main as main_mod

    return main_mod


def _client_class():
    return _main_module().MinesweeperClient


async def cmd_session_save(args: Any) -> dict[str, Any]:
    src = args.source_opt or args.source
    if src is None:
        raise CLIError("session save requires a source path", exit_code=EXIT_USAGE, error_code="missing_source")
    source = expand_path(src)
    target = resolve_session_path(args)
    require_existing_session_file(source)
    stored = load_session_file(source)
    if source.resolve() == target.resolve():
        meta = session_file_metadata(target)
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
    from ...auth.persistence import save_session_file

    save_session_file(target, device_id=stored.device_id, session_token=stored._session_token)
    meta = session_file_metadata(target)
    meta["saved_from"] = str(source)
    meta["saved"] = True
    return meta


async def cmd_session_restore(args: Any) -> dict[str, Any]:
    session_path = resolve_session_path(args)
    require_existing_session_file(session_path)
    MinesweeperClient = _client_class()
    client = await MinesweeperClient.from_session_file(session_path)
    try:
        if args.connect:
            await client.connect_role(args.connect)
        info = client.auth.get_session_info()
        data = session_info_payload(info, session_file=session_path)
        data["restored"] = True
        data["connected_role"] = args.connect
        return data
    finally:
        await client.close()


async def cmd_session_inspect(args: Any) -> dict[str, Any]:
    session_path = resolve_session_path(args)
    require_existing_session_file(session_path)
    data = session_file_metadata(session_path)
    if args.live:
        MinesweeperClient = _client_class()
        client = await MinesweeperClient.from_session_file(session_path)
        try:
            if args.connect:
                await client.connect_role(args.connect)
            data["session_info"] = session_info_payload(client.auth.get_session_info())
            data["live_verified"] = True
        finally:
            await client.close()
    else:
        data["live_verified"] = False
        data["note"] = "Local inspection only; no network call performed."
    return data
