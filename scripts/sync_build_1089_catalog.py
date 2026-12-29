#!/usr/bin/env python3
"""Idempotently register the 4 build-1089 WebSocket controllers in the protocol catalog.

Offline-reproducible by default: writes the 4 new controller JSON files to both
`protocol/controllers/` and `src/minesweeper_sdk/_protocol_data/protocol/controllers/`,
updates `protocol/websocket/controllers.json`, `protocol/REQUEST_SCHEMAS.json` (+ mirror),
`protocol/RESPONSE_SCHEMAS.json` (+ mirror), and recomputes aggregates in
`protocol/analysis/SCHEMA_COVERAGE.json` and `discovery/inventory.json` from all
`protocol/controllers/*.json` files.

Existing controller JSON files are never overwritten.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BUILD_VERSION = 1089
LIVE_BASE_URL = "https://minesweeper.online"

BUILD_1089_CONTROLLERS: dict[str, dict[str, Any]] = {
    "AdminGetSameIpsWS": {
        "controller": "AdminGetSameIpsWS",
        "minified_class": "ea",
        "rpc_method": "AdminGetSameIpsWS",
        "role": "main",
        "category": "moderation_and_admin",
        "communication_class": "request-response",
        "flags": {
            "skipRateLimit": False,
            "limitedFunctionality": False,
            "closesSession": False,
            "sensitiveRequest": False,
        },
        "source_location": "index-1089.js@779403",
        "call_sites": [
            {
                "type": "direct_new",
                "offset": 779403,
                "arg_count": 2,
                "has_callback": True,
            }
        ],
        "request_schema": {
            "kind": "object",
            "param_count": 2,
            "nullable": False,
            "fields": {
                "userId": {
                    "type": "expression",
                    "nullable": False,
                },
                "countOnly": {
                    "type": "expression",
                    "nullable": True,
                },
            },
            "evidence_label": "static-derived",
        },
        "response_schema": {
            "associated_event": "ApiEvent",
            "evidence_label": "static-derived",
            "fields": {
                "count": "number|null",
                "duplicates": "array|null",
                "userData": "object|null",
                "shadowIps": "array|null",
                "shadowDeviceIds": "array|null",
            },
        },
        "runtime_verification": {
            "status": "static-only",
            "build": BUILD_VERSION,
        },
        "mapping_completeness": "complete",
        "confidence": "high",
    },
    "GetAllTalentsWS": {
        "controller": "GetAllTalentsWS",
        "minified_class": "rm",
        "rpc_method": "GetAllTalentsWS",
        "role": "main",
        "category": "general",
        "communication_class": "request-response",
        "flags": {
            "skipRateLimit": False,
            "limitedFunctionality": False,
            "closesSession": False,
            "sensitiveRequest": False,
        },
        "source_location": "index-1089.js@1012869",
        "call_sites": [
            {
                "type": "direct_new",
                "offset": 1012869,
                "arg_count": 2,
                "has_callback": True,
            }
        ],
        "request_schema": {
            "kind": "object",
            "param_count": 2,
            "nullable": False,
            "fields": {
                "page": {
                    "type": "expression",
                    "nullable": True,
                },
            },
            "evidence_label": "static-derived",
        },
        "response_schema": {
            "associated_event": "ApiEvent",
            "evidence_label": "static-derived",
        },
        "runtime_verification": {
            "status": "static-only",
            "build": BUILD_VERSION,
        },
        "mapping_completeness": "partial",
        "confidence": "medium",
    },
    "GetGuessesWS": {
        "controller": "GetGuessesWS",
        "minified_class": "Yo",
        "rpc_method": "GetGuessesWS",
        "role": "hint",
        "category": "hints",
        "communication_class": "request-response",
        "flags": {
            "skipRateLimit": False,
            "limitedFunctionality": False,
            "closesSession": False,
            "sensitiveRequest": False,
        },
        "source_location": "index-1089.js@289599",
        "call_sites": [
            {
                "type": "direct_new",
                "offset": 289599,
                "arg_count": 2,
                "has_callback": True,
            }
        ],
        "request_schema": {
            "kind": "object",
            "param_count": 2,
            "nullable": False,
            "fields": {
                "gameId": {
                    "type": "expression",
                    "nullable": False,
                },
            },
            "evidence_label": "static-derived",
        },
        "response_schema": {
            "associated_event": "ApiEvent",
            "evidence_label": "static-derived",
            "fields": {
                "guesses": "array|null",
                "guessCalculationMs": "number|null",
            },
        },
        "runtime_verification": {
            "status": "static-only",
            "build": BUILD_VERSION,
        },
        "mapping_completeness": "complete",
        "confidence": "high",
    },
    "GetWinChanceWS": {
        "controller": "GetWinChanceWS",
        "minified_class": "Zo",
        "rpc_method": "GetWinChanceWS",
        "role": "hint",
        "category": "hints",
        "communication_class": "request-response",
        "flags": {
            "skipRateLimit": False,
            "limitedFunctionality": False,
            "closesSession": False,
            "sensitiveRequest": False,
        },
        "source_location": "index-1089.js@289690",
        "call_sites": [
            {
                "type": "direct_new",
                "offset": 289690,
                "arg_count": 2,
                "has_callback": True,
            }
        ],
        "request_schema": {
            "kind": "object",
            "param_count": 2,
            "nullable": False,
            "fields": {
                "gameId": {
                    "type": "expression",
                    "nullable": False,
                },
            },
            "evidence_label": "static-derived",
        },
        "response_schema": {
            "associated_event": "ApiEvent",
            "evidence_label": "static-derived",
            "fields": {
                "probability": "number|null",
            },
        },
        "runtime_verification": {
            "status": "static-only",
            "build": BUILD_VERSION,
        },
        "mapping_completeness": "complete",
        "confidence": "high",
    },
}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> bool:
    """Write formatted JSON only when content changes; return True if modified."""
    rendered = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == rendered:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    return True


def _ws_controller_summary(record: dict[str, Any]) -> dict[str, Any]:
    flags = record["flags"]
    return {
        "controller": record["controller"],
        "role": record["role"],
        "category": record["category"],
        "skipRateLimit": flags["skipRateLimit"],
        "limitedFunctionality": flags["limitedFunctionality"],
        "closesSession": flags["closesSession"],
        "sensitiveRequest": flags["sensitiveRequest"],
        "observed_request_keys": sorted(record["request_schema"].get("fields", {}).keys()),
        "callsite_count": len(record.get("call_sites", [])),
        "status": "discovered",
        "confidence": record["confidence"],
        "evidence": record["source_location"],
    }


def _fetch_live_check() -> None:
    """Optionally probe the live bundle to verify controller names are present."""
    req = urllib.request.Request(LIVE_BASE_URL, headers={"User-Agent": "minesweeper-sdk-sync/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    match = re.search(r"/js/index-(\d+)\.js", html)
    if not match:
        print("LIVE CHECK: could not locate /js/index-<build>.js in homepage HTML")
        return
    build = int(match.group(1))
    bundle_url = f"{LIVE_BASE_URL}/js/index-{build}.js"
    bundle_req = urllib.request.Request(bundle_url, headers={"User-Agent": "minesweeper-sdk-sync/1.0"})
    with urllib.request.urlopen(bundle_req, timeout=30) as resp:
        bundle_js = resp.read().decode("utf-8", errors="replace")
    print(f"LIVE CHECK: fetched {bundle_url} ({len(bundle_js)} bytes)")
    for name in sorted(BUILD_1089_CONTROLLERS):
        present = name in bundle_js
        print(f"  - {name}: {'FOUND' if present else 'MISSING'}")


def sync_catalog(root: Path = ROOT) -> dict[str, int]:
    """Idempotently sync the 4 build-1089 controllers and recompute catalog counts."""
    ctrl_dir = root / "protocol" / "controllers"
    mirror_ctrl_dir = root / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol" / "controllers"

    written_files = 0
    for name, record in BUILD_1089_CONTROLLERS.items():
        for target_dir in (ctrl_dir, mirror_ctrl_dir):
            target = target_dir / f"{name}.json"
            if target.exists():
                continue
            if _write_json(target, record):
                written_files += 1

    # Update protocol/websocket/controllers.json
    ws_path = root / "protocol" / "websocket" / "controllers.json"
    ws_data = _read_json(ws_path)
    existing_names = {entry["controller"] for entry in ws_data["controllers"]}
    for name, record in BUILD_1089_CONTROLLERS.items():
        if name not in existing_names:
            ws_data["controllers"].append(_ws_controller_summary(record))
            existing_names.add(name)

    role_counts = Counter(entry["role"] for entry in ws_data["controllers"])
    cat_counts = Counter(entry["category"] for entry in ws_data["controllers"])
    ws_data["count"] = len(ws_data["controllers"])
    ws_data["by_role"] = dict(role_counts)
    ws_data["by_category"] = dict(cat_counts)
    if _write_json(ws_path, ws_data):
        written_files += 1

    # Update REQUEST_SCHEMAS.json and RESPONSE_SCHEMAS.json (+ mirrors)
    for schema_name, field_key in (
        ("REQUEST_SCHEMAS.json", "request_schema"),
        ("RESPONSE_SCHEMAS.json", "response_schema"),
    ):
        for target_path in (
            root / "protocol" / schema_name,
            root / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol" / schema_name,
        ):
            schema_data = _read_json(target_path)
            for name, record in BUILD_1089_CONTROLLERS.items():
                if name not in schema_data:
                    schema_data[name] = record[field_key]
            if _write_json(target_path, schema_data):
                written_files += 1

    # Recompute aggregates directly from all protocol/controllers/*.json files
    completeness_counts: Counter[str] = Counter()
    comm_counts: Counter[str] = Counter()
    rt_counts: Counter[str] = Counter()
    controller_files = sorted(ctrl_dir.glob("*.json"))
    for path in controller_files:
        rec = _read_json(path)
        completeness_counts[rec.get("mapping_completeness", "partial")] += 1
        comm_counts[rec.get("communication_class", "unknown")] += 1
        rt_counts[rec.get("runtime_verification", {}).get("status", "static-only")] += 1

    total = len(controller_files)
    completeness_dict = dict(sorted(completeness_counts.items()))
    comm_dict = dict(sorted(comm_counts.items()))
    rt_dict = dict(sorted(rt_counts.items()))

    # Update protocol/analysis/SCHEMA_COVERAGE.json
    cov_path = root / "protocol" / "analysis" / "SCHEMA_COVERAGE.json"
    cov_data = _read_json(cov_path)
    cov_data["total_controllers"] = total
    cov_data["mapping_completeness"] = completeness_dict
    cov_data["communication_classification"] = comm_dict
    cov_data["runtime_verification"] = rt_dict
    if _write_json(cov_path, cov_data):
        written_files += 1

    # Update discovery/inventory.json
    inv_path = root / "discovery" / "inventory.json"
    inv_data = _read_json(inv_path)
    inv_data.setdefault("summary", {})["ws_rpc_controllers"] = total
    proto_cat = inv_data.setdefault("protocol_catalog", {})
    proto_cat["total_controllers"] = total
    existing_comp = proto_cat.get("mapping_completeness", {})
    proto_cat["mapping_completeness"] = {
        **completeness_dict,
        "unresolved": existing_comp.get("unresolved", 0),
    }
    proto_cat["communication_classification"] = comm_dict
    proto_cat["combined_runtime_verification"] = rt_dict
    if _write_json(inv_path, inv_data):
        written_files += 1

    return {"total_controllers": total, "written_files": written_files}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync build-1089 controllers into the protocol catalog.")
    parser.add_argument(
        "--fetch-live",
        action="store_true",
        help="Optionally fetch the live homepage and JS bundle to verify controller presence.",
    )
    args = parser.parse_args()

    if args.fetch_live:
        _fetch_live_check()

    result = sync_catalog()
    print(
        f"SYNC COMPLETE: total_controllers={result['total_controllers']}, "
        f"files_updated={result['written_files']}"
    )


if __name__ == "__main__":
    main()
