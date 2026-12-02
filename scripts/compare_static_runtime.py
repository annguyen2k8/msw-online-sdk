#!/usr/bin/env python3
"""Compare runtime captured frames against static baseline (controllers, events, schemas)."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    inv = json.loads((ROOT / "protocol" / "runtime" / "FRAME_INVENTORY.json").read_text(encoding="utf-8"))
    raw = json.loads((ROOT / "evidence" / "LIVE_VERIFIED" / "raw_capture_redacted.json").read_text(encoding="utf-8"))
    static_ctrls = json.loads((ROOT / "protocol" / "websocket" / "controllers.json").read_text(encoding="utf-8"))["controllers"]
    static_events = json.loads((ROOT / "protocol" / "websocket" / "events.json").read_text(encoding="utf-8"))

    # Collect invoked controllers and correlated responses from raw frames
    invoked = {}       # ctrl -> list of (node, req_id)
    responses = {}     # req_id_key (node, req_id) -> handler_name, payload_struct
    observed_typed_events = {}
    observed_proto_events = set()
    unknown_events = []

    for cap in raw["captures"]:
        node = cap["node"]
        for f in cap["frames"]:
            eio = f["eio_type"]
            sio = f["sio_type"]
            parsed = f.get("parsed")

            if eio == "MESSAGE" and sio == "CONNECT":
                observed_proto_events.add("connect")
            elif eio == "MESSAGE" and sio == "DISCONNECT":
                observed_proto_events.add("disconnect")
            elif eio == "MESSAGE" and sio == "ACK" and f.get("ack_id") == 0:
                observed_proto_events.add("p")
            elif eio == "MESSAGE" and sio == "EVENT" and isinstance(parsed, list) and parsed:
                ev = parsed[0]
                if ev in ("authorized", "request", "response", "p", "server_error", "session_revoked", "connect_error"):
                    observed_proto_events.add(ev)
                else:
                    unknown_events.append(ev)

                if ev == "request" and len(parsed) >= 2 and isinstance(parsed[1], list):
                    ctrl, req_obj, rid = parsed[1][0], parsed[1][1], parsed[1][2]
                    invoked.setdefault(ctrl, []).append({"node": node, "req_id": rid, "req_type": type(req_obj).__name__})
                elif ev == "response" and len(parsed) >= 2 and isinstance(parsed[1], list):
                    rid, handler_name, payload = parsed[1][0], parsed[1][1], parsed[1][2]
                    observed_typed_events.setdefault(handler_name, []).append({
                        "node": node,
                        "req_id": rid,
                        "payload_type": type(payload).__name__,
                    })
                    if rid is not None:
                        responses[(node, rid)] = handler_name

    # Build RPC_VERIFICATION.json
    rpc_records = []
    known_ctrl_names = {c["controller"] for c in static_ctrls}
    for c in static_ctrls:
        name = c["controller"]
        inv_list = invoked.get(name, [])
        if not inv_list:
            status = "static-only"
        else:
            verified = any((item["node"], item["req_id"]) in responses for item in inv_list)
            status = "runtime-response-verified" if verified else "runtime-invoked"
        rpc_records.append({
            "controller": name,
            "role": c["role"],
            "category": c["category"],
            "classification": status,
            "invocations": inv_list,
            "response_handlers": [
                responses[(item["node"], item["req_id"])]
                for item in inv_list
                if (item["node"], item["req_id"]) in responses
            ],
        })

    unresolved_ctrls = [k for k in invoked if k not in known_ctrl_names]
    rpc_counts = dict(Counter(r["classification"] for r in rpc_records))
    rpc_out = {
        "total_static_controllers": len(static_ctrls),
        "classification_counts": rpc_counts,
        "unresolved_runtime_controllers": unresolved_ctrls,
        "controllers": rpc_records,
    }
    out_runtime = ROOT / "protocol" / "runtime"
    out_runtime.mkdir(parents=True, exist_ok=True)
    (out_runtime / "RPC_VERIFICATION.json").write_text(json.dumps(rpc_out, indent=2) + "\n", encoding="utf-8")

    # Build EVENT_VERIFICATION.json
    typed_records = []
    for ev in static_events["typed_response_events"]:
        name = ev["event_name"]
        obs = observed_typed_events.get(name, [])
        typed_records.append({
            "event_name": name,
            "minified_class": ev["minified_class"],
            "status": "confirmed" if obs else "unobserved",
            "observations": obs,
        })

    proto_records = []
    for pev in static_events["protocol_events"]:
        proto_records.append({
            "event_name": pev,
            "status": "confirmed" if pev in observed_proto_events else "unobserved",
        })

    known_typed = {e["event_name"] for e in static_events["typed_response_events"]}
    unknown_typed = [k for k in observed_typed_events if k not in known_typed]

    ev_out = {
        "typed_events_total": len(typed_records),
        "typed_events_confirmed": sum(1 for r in typed_records if r["status"] == "confirmed"),
        "typed_events_unobserved": sum(1 for r in typed_records if r["status"] == "unobserved"),
        "protocol_events_total": len(proto_records),
        "protocol_events_confirmed": sum(1 for r in proto_records if r["status"] == "confirmed"),
        "unknown_protocol_events": unknown_events,
        "unknown_typed_events": unknown_typed,
        "protocol_events": proto_records,
        "typed_events": typed_records,
    }
    (out_runtime / "EVENT_VERIFICATION.json").write_text(json.dumps(ev_out, indent=2) + "\n", encoding="utf-8")

    print("RPC classification:", rpc_counts)
    print(f"Typed events confirmed: {ev_out['typed_events_confirmed']}/{ev_out['typed_events_total']}")
    print(f"Protocol events confirmed: {ev_out['protocol_events_confirmed']}/{ev_out['protocol_events_total']}")


if __name__ == "__main__":
    main()
