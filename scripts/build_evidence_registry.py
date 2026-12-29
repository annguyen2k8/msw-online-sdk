#!/usr/bin/env python3
"""Build canonical evidence/EVIDENCE_REGISTRY.json and regenerate discovery/COVERAGE_MATRIX.md."""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from minesweeper_sdk.models import SafetyClass  # noqa: E402
from minesweeper_sdk.schemas.loader import SchemaLoader  # noqa: E402


def _find_sdk_controllers() -> dict[str, list[str]]:
    """Find controllers actually wrapped in SDK RPC modules (client, domains, auth)."""
    sdk_dir = ROOT / "src" / "minesweeper_sdk"
    ctrl_names = {p.stem for p in (ROOT / "protocol" / "controllers").glob("*.json")}
    wrapper_files: list[Path] = []
    client_py = sdk_dir / "client.py"
    if client_py.is_file():
        wrapper_files.append(client_py)
    wrapper_files.extend(sorted((sdk_dir / "domains").glob("*.py")))
    wrapper_files.extend(sorted((sdk_dir / "auth").glob("*.py")))

    found: dict[str, list[str]] = {}
    for py in wrapper_files:
        text = py.read_text(encoding="utf-8")
        rel = str(py.relative_to(ROOT))
        for name in ctrl_names:
            if f'"{name}"' in text or f"'{name}'" in text:
                found.setdefault(name, []).append(rel)
    for paths in found.values():
        paths.sort()
    return found


def _find_pipeline_referenced_controllers() -> dict[str, list[str]]:
    """Find controllers passively referenced in evidence_pipeline and profile_integration."""
    sdk_dir = ROOT / "src" / "minesweeper_sdk"
    ctrl_names = {p.stem for p in (ROOT / "protocol" / "controllers").glob("*.json")}
    pipeline_files: list[Path] = sorted((sdk_dir / "evidence_pipeline").glob("*.py"))
    pi_py = sdk_dir / "profile_integration.py"
    if pi_py.is_file():
        pipeline_files.append(pi_py)

    found: dict[str, list[str]] = {}
    for py in pipeline_files:
        text = py.read_text(encoding="utf-8")
        rel = str(py.relative_to(ROOT))
        for name in ctrl_names:
            if f'"{name}"' in text or f"'{name}'" in text:
                found.setdefault(name, []).append(rel)
    for paths in found.values():
        paths.sort()
    return found


def _find_mock_verified_controllers() -> dict[str, list[str]]:
    tests_dir = ROOT / "tests"
    ctrl_names = {p.stem for p in (ROOT / "protocol" / "controllers").glob("*.json")}
    found: dict[str, list[str]] = {}
    for py in sorted(tests_dir.rglob("*.py")):
        text = py.read_text(encoding="utf-8")
        rel = str(py.relative_to(ROOT))
        for name in ctrl_names:
            if f'"{name}"' in text:
                found.setdefault(name, []).append(rel)
    return found


def main() -> None:
    loader = SchemaLoader(ROOT)
    ctrls = loader.load_controllers()

    rpc_ver = {
        c["controller"]: c
        for c in json.loads((ROOT / "protocol" / "runtime" / "RPC_VERIFICATION.json").read_text(encoding="utf-8"))[
            "controllers"
        ]
    }
    sel_ver = json.loads(
        (ROOT / "evidence" / "LIVE_VERIFIED" / "selective_verification_redacted.json").read_text(encoding="utf-8")
    )["results"]
    ro_ver_path = ROOT / "evidence" / "LIVE_VERIFIED" / "readonly_verification_redacted.json"
    ro_ver = json.loads(ro_ver_path.read_text(encoding="utf-8")).get("results", {}) if ro_ver_path.exists() else {}

    sdk_ctrls = _find_sdk_controllers()
    pipeline_ctrls = _find_pipeline_referenced_controllers()
    mock_ctrls = _find_mock_verified_controllers()

    registry_entries: dict[str, dict] = {}
    matrix_rows: list[str] = []
    class_counts: Counter[str] = Counter()

    for name in sorted(ctrls):
        meta = ctrls[name]
        raw = json.loads((ROOT / "protocol" / "controllers" / f"{name}.json").read_text(encoding="utf-8"))
        rv = rpc_ver.get(name, {})
        sv = sel_ver.get(name) or {}
        rov = ro_ver.get(name) or {}

        run2_cls = rv.get("classification", "static-only")
        sel_cls = sv.get("status")
        ro_cls = rov.get("status")
        capture_available = (
            run2_cls == "runtime-response-verified"
            or sel_cls == "runtime-response-verified"
            or ro_cls == "runtime-response-verified"
        )
        runtime_response_verified = meta.runtime_status == "runtime-response-verified"
        runtime_invoked = (
            runtime_response_verified
            or run2_cls in ("runtime-invoked", "runtime-response-verified")
            or bool(sv)
            or bool(rov and ro_cls not in ("skipped_requires_auth", "skipped_no_sample_id"))
        )
        sdk_files = sdk_ctrls.get(name, [])
        pipeline_files = pipeline_ctrls.get(name, [])
        sdk_implemented = bool(sdk_files)
        test_files = mock_ctrls.get(name, [])
        mock_verified = bool(test_files)

        evidence_sources: list[str] = [raw.get("source_location", "assets/index-1064.js")]
        if run2_cls == "runtime-response-verified":
            evidence_sources.append("evidence/LIVE_VERIFIED/raw_capture_redacted.json")
        if sel_cls == "runtime-response-verified":
            evidence_sources.append("evidence/LIVE_VERIFIED/selective_verification_redacted.json")
        if ro_cls == "runtime-response-verified":
            evidence_sources.append("evidence/LIVE_VERIFIED/readonly_verification_redacted.json")
        if runtime_response_verified and not capture_available:
            evidence_sources.append(f"protocol/controllers/{name}.json")
        for tf in test_files[:3]:
            evidence_sources.append(tf)

        if runtime_response_verified:
            classification = "LIVE_VERIFIED"
            priority = "P0"
            if capture_available:
                notes = "Live capture & response verified in evidence/LIVE_VERIFIED/"
            else:
                notes = "Runtime-response-verified in protocol/controllers (no raw capture saved)"
        elif sdk_implemented:
            classification = "IMPLEMENTED"
            priority = "P0"
            notes = "Wrapped in SDK (static-only protocol status; mock-verified)"
        elif meta.safety_class == SafetyClass.UNKNOWN:
            classification = "UNSUPPORTED"
            priority = "P2"
            notes = "Excluded by safety policy (Unknown safety class)"
        elif meta.safety_class == SafetyClass.ADMINISTRATIVE:
            classification = "BLOCKED"
            priority = "P2"
            notes = "Excluded by safety policy (Administrative)"
        elif meta.safety_class == SafetyClass.STATE_CHANGING:
            classification = "BLOCKED"
            priority = "P2"
            notes = "Mutating RPC; gated behind allow_state_changing"
        elif meta.safety_class == SafetyClass.SENSITIVE:
            if meta.mapping_completeness == "complete":
                classification = "SCHEMA_KNOWN"
                priority = "P2"
                notes = "Sensitive RPC (gated behind allow_unsafe_controllers); static schema known"
            else:
                classification = "BLOCKED"
                priority = "P2"
                notes = "Sensitive RPC; gated behind allow_unsafe_controllers"
        else:
            classification = "SCHEMA_KNOWN"
            priority = "P1"
            notes = f"Safe {meta.safety_class.value} RPC not yet wrapped in domain service"

        class_counts[classification] += 1
        registry_entries[name] = {
            "controller": name,
            "role": meta.role,
            "category": meta.category,
            "safety_class": meta.safety_class.value,
            "static_discovered": True,
            "runtime_invoked": runtime_invoked,
            "runtime_response_verified": runtime_response_verified,
            "capture_available": capture_available,
            "mock_verified": mock_verified,
            "sdk_implemented": sdk_implemented,
            "sdk_files": sdk_files,
            "pipeline_files": pipeline_files,
            "coverage_classification": classification,
            "evidence_sources": evidence_sources,
        }

        resp_ev = meta.associated_event.replace("|", r"\|")
        matrix_rows.append(
            f"| `{name}` | {meta.category} | `{meta.role}` | `{meta.safety_class.value}` | "
            f"`{meta.request_kind}` | `{resp_ev}` | `{classification}` | {priority} | {notes} |"
        )

    summary = {
        "total_controllers": len(registry_entries),
        "static_discovered": len(registry_entries),
        "runtime_invoked": sum(1 for e in registry_entries.values() if e["runtime_invoked"]),
        "runtime_response_verified": sum(1 for e in registry_entries.values() if e["runtime_response_verified"]),
        "capture_available": sum(1 for e in registry_entries.values() if e["capture_available"]),
        "mock_verified": sum(1 for e in registry_entries.values() if e["mock_verified"]),
        "sdk_implemented": sum(1 for e in registry_entries.values() if e["sdk_implemented"]),
        "coverage_classifications": dict(sorted(class_counts.items())),
    }

    reg_path = ROOT / "evidence" / "EVIDENCE_REGISTRY.json"
    reg_path.write_text(
        json.dumps({"summary": summary, "controllers": registry_entries}, indent=2) + "\n",
        encoding="utf-8",
    )

    md_lines = [
        "# Minesweeper SDK — Full Protocol & Feature Coverage Matrix",
        "",
        "Auto-generated from canonical `protocol/controllers/*.json` and `evidence/EVIDENCE_REGISTRY.json`.",
        "",
        "## Summary",
        "",
        f"- **Total Controllers**: **{summary['total_controllers']}**",
        f"- **LIVE_VERIFIED (`runtime_response_verified`)**: **{class_counts['LIVE_VERIFIED']}** "
        f"(`{summary['capture_available']}` with saved captures in `evidence/LIVE_VERIFIED/`, "
        f"`{summary['runtime_response_verified'] - summary['capture_available']}` verified in `protocol/controllers/*.json` without raw capture)",
        f"- **IMPLEMENTED (SDK-wrapped, `static-only` protocol)**: **{class_counts['IMPLEMENTED']}**",
        f"- **SCHEMA_KNOWN (unwrapped safe or complete-schema)**: **{class_counts['SCHEMA_KNOWN']}**",
        f"- **BLOCKED (gated by `SafetyClass`)**: **{class_counts['BLOCKED']}**",
        f"- **UNSUPPORTED (`Unknown` safety class)**: **{class_counts['UNSUPPORTED']}**",
        "",
        "| Controller | Category | Role | Safety | Request Schema | Response Schema | Classification | Priority | Notes |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        *matrix_rows,
        "",
    ]
    (ROOT / "discovery" / "COVERAGE_MATRIX.md").write_text("\n".join(md_lines), encoding="utf-8")
    print("Built evidence/EVIDENCE_REGISTRY.json and discovery/COVERAGE_MATRIX.md:", json.dumps(summary))


if __name__ == "__main__":
    main()
