"""Parity tests between actual SDK wrappers, EVIDENCE_REGISTRY, COVERAGE_MATRIX, and M31 audit."""

import json
from pathlib import Path

from tests.fixtures.paths import DISCOVERY_DIR, EVIDENCE_DIR, PROTOCOL_DIR, SRC_DIR


def _actual_sdk_wrapped_controllers() -> set[str]:
    ctrl_names = {p.stem for p in (PROTOCOL_DIR / "controllers").glob("*.json")}
    pkg_dir = SRC_DIR / "minesweeper_sdk"
    wrapper_files: list[Path] = [pkg_dir / "client.py"]
    wrapper_files.extend(sorted((pkg_dir / "domains").glob("*.py")))
    wrapper_files.extend(sorted((pkg_dir / "auth").glob("*.py")))

    found: set[str] = set()
    for py in wrapper_files:
        text = py.read_text(encoding="utf-8")
        for name in ctrl_names:
            if f'"{name}"' in text or f"'{name}'" in text:
                found.add(name)
    return found


def test_evidence_registry_matches_actual_sdk_wrappers() -> None:
    registry = json.loads((EVIDENCE_DIR / "EVIDENCE_REGISTRY.json").read_text(encoding="utf-8"))
    ctrls = registry["controllers"]
    reg_implemented = {name for name, info in ctrls.items() if info["sdk_implemented"]}
    actual_implemented = _actual_sdk_wrapped_controllers()

    assert reg_implemented == actual_implemented
    assert len(reg_implemented) == 68
    assert registry["summary"]["sdk_implemented"] == len(reg_implemented)
    assert all("pipeline_files" in info and isinstance(info["pipeline_files"], list) for info in ctrls.values())


def test_coverage_matrix_matches_evidence_registry() -> None:
    registry = json.loads((EVIDENCE_DIR / "EVIDENCE_REGISTRY.json").read_text(encoding="utf-8"))
    ctrls = registry["controllers"]
    summary = registry["summary"]

    assert summary["total_controllers"] == 250
    assert summary["sdk_implemented"] == 68
    assert summary["runtime_response_verified"] == 40
    assert summary["capture_available"] == 10
    assert sum(1 for v in ctrls.values() if v["sdk_implemented"]) == summary["sdk_implemented"]
    assert sum(1 for v in ctrls.values() if v["runtime_response_verified"]) == summary["runtime_response_verified"]
    assert sum(1 for v in ctrls.values() if v["capture_available"]) == summary["capture_available"]

    rows = [
        line
        for line in (DISCOVERY_DIR / "COVERAGE_MATRIX.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| `")
    ]
    assert len(rows) == 250

    row_by_ctrl: dict[str, str] = {}
    for row in rows:
        cols = [c.strip() for c in row.replace(r"\|", "PIPE").split("|")[1:-1]]
        name = cols[0].strip("`")
        row_by_ctrl[name] = cols[6].strip("`")

    for name, info in ctrls.items():
        if info["sdk_implemented"]:
            assert row_by_ctrl[name] in {"LIVE_VERIFIED", "IMPLEMENTED"}, (
                f"{name} is wrapped in SDK but marked {row_by_ctrl[name]}"
            )


def test_api_inventory_audit_json_consistency() -> None:
    audit = json.loads((DISCOVERY_DIR / "API_INVENTORY_AUDIT.json").read_text(encoding="utf-8"))
    registry = json.loads((EVIDENCE_DIR / "EVIDENCE_REGISTRY.json").read_text(encoding="utf-8"))
    reg_implemented = {name for name, info in registry["controllers"].items() if info["sdk_implemented"]}

    summary = audit["summary"]
    assert summary["total_controllers"] == 250
    assert summary["http_endpoints_count"] == len(audit["http_endpoints"]) == 11
    assert summary["unwrapped_safe_count"] == len(audit["unwrapped_safe"]) == 26
    assert summary["unknown_safety_count"] == len(audit["unknown_safety"]) == 16
    assert summary["wrapped_static_only_count"] == len(audit["wrapped_static_only"]) == 28
    assert summary["live_verified_without_capture"] == len(audit["live_verified_without_capture"]) == 30

    unwrapped_names = {item["controller"] for item in audit["unwrapped_safe"]}
    assert unwrapped_names.isdisjoint(reg_implemented)

    drift = audit["build_drift"]
    assert drift["baseline_build"] == 1064
    assert drift["live_build"] >= drift["baseline_build"]
    assert drift["live_controllers"] == drift["baseline_controllers"] + len(drift["added_controllers"]) - len(
        drift["removed_controllers"]
    )
    assert len(drift["added_controllers"]) == 4
