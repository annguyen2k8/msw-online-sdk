#!/usr/bin/env python3
"""Offline Protocol Inspection Utility for minesweeper.online (Python 3.14, zero network)."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def load_json_file(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required protocol artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_static_controllers(root: Path) -> dict[str, dict[str, Any]]:
    data = load_json_file(root / "protocol" / "websocket" / "controllers.json")
    return {c["controller"]: c for c in data["controllers"]}


def load_static_events(root: Path) -> tuple[set[str], set[str]]:
    data = load_json_file(root / "protocol" / "websocket" / "events.json")
    typed = {e["event_name"] for e in data["typed_response_events"]}
    proto = set(data["protocol_events"])
    return typed, proto


def load_runtime_frames(root: Path) -> list[dict[str, Any]]:
    data = load_json_file(root / "protocol" / "runtime" / "FRAME_INVENTORY.json")
    return data["frames"]


def correlate_frames(
    controllers: dict[str, dict[str, Any]],
    typed_events: set[str],
    proto_events: set[str],
    frames: list[dict[str, Any]],
    req_schemas: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Correlate runtime frames with static controllers, request IDs, events, and schemas."""
    requests_by_key: dict[tuple[str, int], dict[str, Any]] = {}
    responses_by_key: dict[tuple[str, int], dict[str, Any]] = {}
    invoked_ctrls: set[str] = set()
    verified_ctrls: set[str] = set()
    unmapped_controllers: list[str] = []
    unmapped_events: list[str] = []
    schema_diffs: list[dict[str, Any]] = []

    for f in frames:
        ev = f.get("event_or_rpc")
        node = f.get("node", "")
        cid = f.get("correlation_id")
        if not ev:
            continue

        if ev.startswith("request:"):
            ctrl = ev.split(":", 1)[1]
            if ctrl not in controllers:
                unmapped_controllers.append(ctrl)
            else:
                invoked_ctrls.add(ctrl)
            if isinstance(cid, int) and cid > 0:
                requests_by_key[(node, cid)] = {"controller": ctrl, "payload_structure": f.get("payload_structure")}
            if req_schemas and ctrl in req_schemas:
                static_kind = req_schemas[ctrl].get("kind")
                rt_struct = f.get("payload_structure")
                if static_kind == "null" and rt_struct != "NoneType":
                    schema_diffs.append({"controller": ctrl, "static": static_kind, "runtime": rt_struct})
        elif ev.startswith("response:"):
            handler = ev.split(":", 1)[1]
            if handler not in typed_events:
                unmapped_events.append(handler)
            if isinstance(cid, int) and cid > 0:
                responses_by_key[(node, cid)] = {"handler": handler, "payload_structure": f.get("payload_structure")}
        elif ev != "ack" and ev not in proto_events:
            unmapped_events.append(ev)

    correlated_pairs = []
    for key, req_info in sorted(requests_by_key.items()):
        resp_info = responses_by_key.get(key)
        if resp_info:
            verified_ctrls.add(req_info["controller"])
        correlated_pairs.append({
            "node": key[0],
            "req_id": key[1],
            "controller": req_info["controller"],
            "response_handler": resp_info["handler"] if resp_info else None,
            "verified": resp_info is not None,
        })

    status_counts = Counter()
    for name in sorted(controllers):
        if name in verified_ctrls:
            status_counts["runtime-response-verified"] += 1
        elif name in invoked_ctrls:
            status_counts["runtime-invoked"] += 1
        else:
            status_counts["static-only"] += 1

    return {
        "total_controllers": len(controllers),
        "total_frames": len(frames),
        "classification_counts": dict(sorted(status_counts.items())),
        "correlated_rpcs": correlated_pairs,
        "unmapped_controllers": sorted(set(unmapped_controllers)),
        "unmapped_events": sorted(set(unmapped_events)),
        "schema_discrepancies": schema_diffs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline protocol inspection utility")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="Project root directory")
    parser.add_argument("--export-json", type=Path, default=None, help="Optional path to export JSON report")
    args = parser.parse_args()

    ctrls = load_static_controllers(args.root)
    typed_ev, proto_ev = load_static_events(args.root)
    frames = load_runtime_frames(args.root)
    req_schemas_path = args.root / "protocol" / "REQUEST_SCHEMAS.json"
    req_schemas = load_json_file(req_schemas_path) if req_schemas_path.exists() else None

    report = correlate_frames(ctrls, typed_ev, proto_ev, frames, req_schemas=req_schemas)
    out_text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.export_json:
        args.export_json.write_text(out_text, encoding="utf-8")
    print(out_text)


if __name__ == "__main__":
    main()
