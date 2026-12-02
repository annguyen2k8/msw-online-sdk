"""Unit tests for scripts/protocol_inspector.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import protocol_inspector as pi  # noqa: E402


def test_correlate_frames_basic():
    controllers = {
        "GetRanksTableWS": {"controller": "GetRanksTableWS", "role": "main"},
        "GetGuidesWS": {"controller": "GetGuidesWS", "role": "main"},
        "UnusedWS": {"controller": "UnusedWS", "role": "main"},
    }
    typed = {"ApiEvent", "ContactsEvent"}
    proto = {"connect", "disconnect", "authorized", "request", "response", "p"}
    frames = [
        {"node": "main5", "event_or_rpc": "request:GetRanksTableWS", "correlation_id": 1001, "payload_structure": "NoneType"},
        {"node": "main5", "event_or_rpc": "response:ApiEvent", "correlation_id": 1001, "payload_structure": ["dict"]},
        {"node": "main5", "event_or_rpc": "request:GetGuidesWS", "correlation_id": 1002, "payload_structure": "NoneType"},
        {"node": "chat1", "event_or_rpc": "response:ContactsEvent", "correlation_id": None, "payload_structure": [[]]},
    ]
    res = pi.correlate_frames(controllers, typed, proto, frames)
    assert res["total_controllers"] == 3
    assert res["classification_counts"] == {
        "runtime-invoked": 1,
        "runtime-response-verified": 1,
        "static-only": 1,
    }
    assert res["unmapped_controllers"] == []
    assert res["unmapped_events"] == []


def test_detects_unmapped_and_schema_diff():
    controllers = {"GetRanksTableWS": {"controller": "GetRanksTableWS", "role": "main"}}
    req_schemas = {"GetRanksTableWS": {"kind": "null"}}
    frames = [
        {"node": "main5", "event_or_rpc": "request:GetRanksTableWS", "correlation_id": 1001, "payload_structure": "dict"},
        {"node": "main5", "event_or_rpc": "request:FakeUnknownWS", "correlation_id": 1002, "payload_structure": "NoneType"},
        {"node": "main5", "event_or_rpc": "response:MysteryEvent", "correlation_id": 1002, "payload_structure": []},
    ]
    res = pi.correlate_frames(controllers, {"ApiEvent"}, {"request", "response"}, frames, req_schemas=req_schemas)
    assert res["unmapped_controllers"] == ["FakeUnknownWS"]
    assert res["unmapped_events"] == ["MysteryEvent"]
    assert res["schema_discrepancies"] == [{"controller": "GetRanksTableWS", "static": "null", "runtime": "dict"}]


def test_offline_repo_deterministic():
    ctrls = pi.load_static_controllers(ROOT)
    typed, proto = pi.load_static_events(ROOT)
    frames = pi.load_runtime_frames(ROOT)
    r1 = pi.correlate_frames(ctrls, typed, proto, frames)
    r2 = pi.correlate_frames(ctrls, typed, proto, frames)
    assert r1 == r2
    assert r1["total_controllers"] == 250
    assert r1["classification_counts"]["runtime-response-verified"] == 5
