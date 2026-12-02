#!/usr/bin/env python3
"""Normalize raw_capture_redacted.json into runtime/FRAME_INVENTORY.json."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "evidence" / "LIVE_VERIFIED" / "raw_capture_redacted.json"
OUT_PATH = ROOT / "protocol" / "runtime" / "FRAME_INVENTORY.json"


def summarize_structure(val, depth=0):
    if depth > 2:
        return type(val).__name__
    if isinstance(val, dict):
        return {k: summarize_structure(v, depth + 1) for k, v in list(val.items())[:25]}
    if isinstance(val, list):
        if not val:
            return []
        return [summarize_structure(val[0], depth + 1)]
    return type(val).__name__


def main() -> None:
    raw = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    normalized_frames = []
    idx = 0

    for cap in raw["captures"]:
        node = cap["node"]
        role = cap["role"]
        for f in cap["frames"]:
            idx += 1
            parsed = f.get("parsed")
            event_or_rpc = None
            correlation_id = None
            payload_struct = None

            if f["eio_type"] == "MESSAGE" and f["sio_type"] == "EVENT" and isinstance(parsed, list) and parsed:
                ev = parsed[0]
                event_or_rpc = ev
                if ev == "request" and len(parsed) >= 2 and isinstance(parsed[1], list) and len(parsed[1]) >= 4:
                    ctrl, req_obj, req_id, ver = parsed[1][:4]
                    event_or_rpc = f"request:{ctrl}"
                    correlation_id = req_id
                    payload_struct = summarize_structure(req_obj)
                elif ev == "response" and len(parsed) >= 2 and isinstance(parsed[1], list) and len(parsed[1]) >= 3:
                    req_id, handler_name, payload = parsed[1][:3]
                    event_or_rpc = f"response:{handler_name}"
                    correlation_id = req_id
                    payload_struct = summarize_structure(payload)
                elif len(parsed) > 1:
                    payload_struct = summarize_structure(parsed[1])
            elif f["eio_type"] == "MESSAGE" and f["sio_type"] == "ACK":
                event_or_rpc = "ack"
                correlation_id = f.get("ack_id")
                payload_struct = summarize_structure(parsed)
            else:
                payload_struct = summarize_structure(parsed)

            normalized_frames.append({
                "frame_id": idx,
                "timestamp": f["timestamp"],
                "node": node,
                "role": role,
                "direction": f["direction"],
                "frame_type": f["frame_type"],
                "eio_packet": f["eio_type"],
                "sio_packet": f["sio_type"],
                "namespace": "/",
                "event_or_rpc": event_or_rpc,
                "correlation_id": correlation_id,
                "payload_structure": payload_struct,
            })

    summary = {
        "captured_at": raw["captured_at"],
        "tool": raw["tool"],
        "total_frames": len(normalized_frames),
        "by_direction": dict(Counter(f["direction"] for f in normalized_frames)),
        "by_eio_packet": dict(Counter(f["eio_packet"] for f in normalized_frames)),
        "by_sio_packet": dict(Counter(f["sio_packet"] for f in normalized_frames)),
        "by_node": dict(Counter(f["node"] for f in normalized_frames)),
        "frames": normalized_frames,
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Normalized {len(normalized_frames)} frames to {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
