"""Offline protocol inspection CLI command handlers."""

from __future__ import annotations

import sys
from dataclasses import asdict
from typing import Any

from ... import __version__
from ...config import _default_protocol_root
from ...inspection.protocol_inspector import OfflineProtocolInspector


def _load_inspector(args: Any) -> OfflineProtocolInspector:
    root = getattr(args, "root", None) or _default_protocol_root()
    return OfflineProtocolInspector(root)


async def cmd_info(args: Any) -> dict[str, Any]:
    """Return SDK version and offline protocol catalog summary."""
    inspector = _load_inspector(args)
    return {
        "sdk_version": __version__,
        "python_version": sys.version.split()[0],
        **inspector.summary(),
    }


async def cmd_inspect(args: Any) -> dict[str, Any]:
    """Inspect offline protocol controllers, events, or redacted frames."""
    inspector = _load_inspector(args)
    if args.controller:
        return asdict(inspector.controllers.get(args.controller))
    if args.list_events:
        return {
            "typed_events": [asdict(e) for e in inspector.events.list_typed()],
            "protocol_events": [asdict(e) for e in inspector.events.list_protocol()],
            "synthetic_events": [asdict(e) for e in inspector.events.list_synthetic()],
        }
    if args.frames:
        return inspector.inspect_frames()
    if args.list_controllers or args.search or args.role or args.status:
        items = inspector.controllers.list_all(
            role=args.role,
            runtime_status=args.status,
            search=args.search,
        )
        return {
            "count": len(items),
            "controllers": [asdict(c) for c in items],
        }
    return inspector.summary()
