"""Offline protocol inspection integrated with the SDK catalog."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

from ..events.registry import EventRegistry
from ..rpc.registry import ControllerRegistry
from ..schemas.loader import SchemaLoader


class OfflineProtocolInspector:
    """Zero-network inspector for controllers, events, schemas, and redacted frames."""

    def __init__(self, protocol_root: Path) -> None:
        self._root = protocol_root
        loader = SchemaLoader(protocol_root)
        self.controllers = ControllerRegistry(loader.load_controllers())
        self.events = EventRegistry(loader.load_events())

    def summary(self) -> dict[str, Any]:
        all_ctrls = self.controllers.list_all()
        by_role = Counter(c.role for c in all_ctrls)
        by_status = Counter(c.runtime_status for c in all_ctrls)
        by_comm = Counter(c.communication_class for c in all_ctrls)
        return {
            "total_controllers": len(all_ctrls),
            "safe_public_controllers": sum(1 for c in all_ctrls if c.is_safe_public),
            "by_role": dict(sorted(by_role.items())),
            "by_runtime_status": dict(sorted(by_status.items())),
            "by_communication_class": dict(sorted(by_comm.items())),
            "typed_events": len(self.events.list_typed()),
            "protocol_events": len(self.events.list_protocol()),
        }

    def inspect_frames(self, frame_inventory_path: Path | None = None) -> dict[str, Any]:
        if frame_inventory_path is not None:
            target = frame_inventory_path
        else:
            candidates = (
                self._root / "protocol" / "runtime" / "FRAME_INVENTORY.json",
                self._root / "runtime" / "FRAME_INVENTORY.json",
                self._root / "evidence" / "LIVE_VERIFIED" / "FRAME_INVENTORY.json",
            )
            target = next((c for c in candidates if c.exists()), candidates[0])
        if not target.exists():
            raise FileNotFoundError(f"Frame inventory not found: {target}")
        data = json.loads(target.read_text(encoding="utf-8"))
        frames = data.get("frames", [])
        return {
            "total_frames": len(frames),
            "by_direction": data.get("by_direction", {}),
            "by_eio_packet": data.get("by_eio_packet", {}),
            "by_sio_packet": data.get("by_sio_packet", {}),
            "by_node": data.get("by_node", {}),
        }
