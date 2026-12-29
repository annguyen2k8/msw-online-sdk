"""Profile CLI command handlers."""

from __future__ import annotations

from typing import Any

from ..context import (
    normalize_profile_payload,
    profile_identity_error,
    resolve_profile_session_path,
    resolved_identity_payload,
    with_client,
)
from ..errors import EXIT_NOT_FOUND, CLIError
from ..profile_presentation import build_profile_presentation


async def _sync_client_metadata_safe(client: Any) -> Any:
    refresher = getattr(client, "refresh_metadata_catalog", None)
    if callable(refresher):
        try:
            return await refresher()
        except Exception:
            pass
    return getattr(client, "metadata_catalog", None)


async def cmd_profile_show(args: Any) -> dict[str, Any]:
    explicit_user_id = args.user_id
    session_path, session_source = resolve_profile_session_path(
        args,
        allow_default=explicit_user_id is None,
    )
    if explicit_user_id is None and session_path is None:
        raise profile_identity_error(session_path=session_path, session_source=session_source)

    client = await with_client(session_file=session_path, connect=True)
    try:
        user_id = explicit_user_id
        if user_id is None:
            info = client.auth.get_session_info()
            user_id = info.user_id
        if user_id is None:
            raise profile_identity_error(session_path=session_path, session_source=session_source)
        profile = await client.player.get_profile(int(user_id), timeout=args.timeout)
        if profile is None:
            raise CLIError(
                f"Player profile not found for user_id={user_id}",
                exit_code=EXIT_NOT_FOUND,
                error_code="profile_not_found",
            )
        data = resolved_identity_payload(
            explicit_user_id=explicit_user_id,
            session_path=session_path,
            session_source=session_source,
        )
        data.update(
            {
                "user_id": int(user_id),
                "profile": normalize_profile_payload(profile),
            }
        )
        catalog = await _sync_client_metadata_safe(client)
        data["presentation"] = build_profile_presentation(
            "profile.show",
            data,
            detailed=bool(getattr(args, "detailed", False)),
            catalog=catalog,
        )
        return data
    finally:
        await client.close()


async def cmd_profile_inventory(args: Any) -> dict[str, Any]:
    explicit_user_id = getattr(args, "user_id", None)
    session_path, session_source = resolve_profile_session_path(
        args,
        allow_default=explicit_user_id is None,
    )
    if explicit_user_id is None and session_path is None:
        raise profile_identity_error(session_path=session_path, session_source=session_source)

    client = await with_client(session_file=session_path, connect=True)
    try:
        user_id = explicit_user_id
        if user_id is None:
            user_id = client.auth.get_session_info().user_id
        if user_id is None:
            raise profile_identity_error(session_path=session_path, session_source=session_source)
        inv = await client.equipment.get_user_items(user_id, timeout=args.timeout)
        data = resolved_identity_payload(
            explicit_user_id=explicit_user_id,
            session_path=session_path,
            session_source=session_source,
        )
        data.update(
            {
                "user_id": int(user_id),
                "inventory": normalize_profile_payload(inv),
            }
        )
        catalog = await _sync_client_metadata_safe(client)
        data["presentation"] = build_profile_presentation(
            "profile.inventory",
            data,
            catalog=catalog,
        )
        return data
    finally:
        await client.close()


async def cmd_profile_equipment(args: Any) -> dict[str, Any]:
    session_path, session_source = resolve_profile_session_path(args, allow_default=True)
    client = await with_client(session_file=session_path, connect=True)
    try:
        eq = await client.equipment.get_equipment_data(timeout=args.timeout)
        data = resolved_identity_payload(
            explicit_user_id=None,
            session_path=session_path,
            session_source=session_source,
        )
        data["equipment"] = normalize_profile_payload(eq)
        catalog = await _sync_client_metadata_safe(client)
        data["presentation"] = build_profile_presentation(
            "profile.equipment",
            data,
            catalog=catalog,
        )
        return data
    finally:
        await client.close()


async def cmd_profile_talents(args: Any) -> dict[str, Any]:
    session_path, session_source = resolve_profile_session_path(args, allow_default=True)
    client = await with_client(session_file=session_path, connect=True)
    try:
        talents = await client.equipment.get_talents_data(timeout=args.timeout)
        data = resolved_identity_payload(
            explicit_user_id=None,
            session_path=session_path,
            session_source=session_source,
        )
        data["talents"] = normalize_profile_payload(talents)
        catalog = await _sync_client_metadata_safe(client)
        data["presentation"] = build_profile_presentation(
            "profile.talents",
            data,
            catalog=catalog,
        )
        return data
    finally:
        await client.close()
