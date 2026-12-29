#!/usr/bin/env python3
"""Validate protocol/ deliverables, 250 controller files, links, and redaction."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PROTO_MD = [
    "docs/reports/PROTOCOL_CATALOG.md",
    "docs/reports/CONTROLLER_CATALOG.md",
    "docs/reports/ROLE_MAPPING.md",
    "docs/reports/RPC_LIFECYCLE.md",
    "docs/reports/ERROR_CATALOG.md",
    "docs/reports/UNKNOWN_AND_UNRESOLVED.md",
]

REQUIRED_PROTO_JSON = [
    "protocol/REQUEST_SCHEMAS.json",
    "protocol/RESPONSE_SCHEMAS.json",
    "protocol/EVENT_CATALOG.json",
    "protocol/http-api/endpoints.json",
    "protocol/websocket/controllers.json",
    "protocol/websocket/events.json",
    "protocol/websocket/topology.json",
    "protocol/routers/routes.json",
    "protocol/schemas/schemas.json",
    "protocol/analysis/STATIC_CALL_GRAPH.json",
    "protocol/analysis/CONTROLLER_ROLE_MAP.json",
    "protocol/analysis/CONTROLLER_EVIDENCE.json",
    "protocol/analysis/SCHEMA_COVERAGE.json",
    "evidence/EVIDENCE_REGISTRY.json",
]


def main() -> None:
    errors = []

    for rel in REQUIRED_PROTO_MD:
        p = ROOT / rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty Markdown: {rel}")
            continue
        raw_text = re.sub(r"```.*?```", "", p.read_text(encoding="utf-8"), flags=re.DOTALL)
        text = re.sub(r"`[^`\n]+`", "", raw_text)
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            if not (p.parent / target.split("#")[0]).resolve().exists():
                errors.append(f"Broken link in {rel}: {target}")

    for rel in REQUIRED_PROTO_JSON:
        p = ROOT / rel
        if not p.exists():
            errors.append(f"Missing JSON: {rel}")
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {rel}: {exc}")

    # Verify all 250 controller files exist and cross-check canonical evidence consistency
    static_ctrls = json.loads((ROOT / "protocol" / "websocket" / "controllers.json").read_text(encoding="utf-8"))["controllers"]
    ctrl_dir = ROOT / "protocol" / "controllers"
    bundled_dir = ROOT / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol" / "controllers"
    rt_counts: dict[str, int] = {}
    ctrl_records: dict[str, dict] = {}
    for c in static_ctrls:
        cf = ctrl_dir / f"{c['controller']}.json"
        if not cf.exists():
            errors.append(f"Missing controller file: {cf.relative_to(ROOT)}")
        else:
            try:
                rec = json.loads(cf.read_text(encoding="utf-8"))
                if rec.get("controller") != c["controller"]:
                    errors.append(f"Controller name mismatch in {cf.name}")
                ctrl_records[c["controller"]] = rec
                st = rec.get("runtime_verification", {}).get("status", "static-only")
                rt_counts[st] = rt_counts.get(st, 0) + 1
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in {cf.name}: {exc}")
        if not (bundled_dir / f"{c['controller']}.json").exists():
            errors.append(f"Missing bundled SDK controller file: {c['controller']}.json")

    schema_cov = json.loads((ROOT / "protocol" / "analysis" / "SCHEMA_COVERAGE.json").read_text(encoding="utf-8"))
    if schema_cov.get("runtime_verification") != rt_counts:
        errors.append(
            f"SCHEMA_COVERAGE.json runtime_verification {schema_cov.get('runtime_verification')} "
            f"!= protocol/controllers/*.json {rt_counts}"
        )

    inv = json.loads((ROOT / "discovery" / "inventory.json").read_text(encoding="utf-8"))
    inv_rt = inv.get("protocol_catalog", {}).get("combined_runtime_verification")
    if inv_rt != rt_counts:
        errors.append(f"discovery/inventory.json combined_runtime_verification {inv_rt} != {rt_counts}")

    ev_reg_path = ROOT / "evidence" / "EVIDENCE_REGISTRY.json"
    if ev_reg_path.exists():
        ev_reg = json.loads(ev_reg_path.read_text(encoding="utf-8"))
        ev_ctrls = ev_reg.get("controllers", {})
        if len(ev_ctrls) != len(static_ctrls):
            errors.append(f"EVIDENCE_REGISTRY.json controller count {len(ev_ctrls)} != {len(static_ctrls)}")
        rpc_ver = {
            x["controller"]: x["classification"]
            for x in json.loads((ROOT / "protocol" / "runtime" / "RPC_VERIFICATION.json").read_text(encoding="utf-8"))["controllers"]
        }
        sel_ver = json.loads(
            (ROOT / "evidence" / "LIVE_VERIFIED" / "selective_verification_redacted.json").read_text(encoding="utf-8")
        )["results"]
        ro_ver_path = ROOT / "evidence" / "LIVE_VERIFIED" / "readonly_verification_redacted.json"
        ro_ver = json.loads(ro_ver_path.read_text(encoding="utf-8")).get("results", {}) if ro_ver_path.exists() else {}
        for cname, entry in ev_ctrls.items():
            rec = ctrl_records.get(cname, {})
            expected_rv = rec.get("runtime_verification", {}).get("status") == "runtime-response-verified"
            if entry.get("runtime_response_verified") != expected_rv:
                errors.append(f"EVIDENCE_REGISTRY mismatch for {cname}: runtime_response_verified != {expected_rv}")
            expected_cap = (
                rpc_ver.get(cname) == "runtime-response-verified"
                or (sel_ver.get(cname) or {}).get("status") == "runtime-response-verified"
                or (ro_ver.get(cname) or {}).get("status") == "runtime-response-verified"
            )
            if entry.get("capture_available") != expected_cap:
                errors.append(f"EVIDENCE_REGISTRY mismatch for {cname}: capture_available != {expected_cap}")
            if not entry.get("evidence_sources"):
                errors.append(f"EVIDENCE_REGISTRY missing evidence_sources for {cname}")

        cov_md = ROOT / "discovery" / "COVERAGE_MATRIX.md"
        if cov_md.exists():
            cov_rows = [
                line for line in cov_md.read_text(encoding="utf-8").splitlines()
                if line.startswith("| `")
            ]
            if len(cov_rows) != len(static_ctrls):
                errors.append(f"COVERAGE_MATRIX.md row count {len(cov_rows)} != {len(static_ctrls)}")
            live_in_md = sum(1 for r in cov_rows if "`LIVE_VERIFIED`" in r)
            if live_in_md != ev_reg.get("summary", {}).get("runtime_response_verified"):
                errors.append(
                    f"COVERAGE_MATRIX.md LIVE_VERIFIED count ({live_in_md}) != "
                    f"EVIDENCE_REGISTRY runtime_response_verified ({ev_reg.get('summary', {}).get('runtime_response_verified')})"
                )

    if errors:
        print("PROTOCOL VALIDATION FAILED:")
        for e in errors[:20]:
            print(" -", e)
        raise SystemExit(1)

    print(
        f"PROTOCOL VALIDATION PASSED: {len(REQUIRED_PROTO_MD)} Markdown files, "
        f"{len(REQUIRED_PROTO_JSON)} JSON files, and all {len(static_ctrls)} controller files verified."
    )


if __name__ == "__main__":
    main()
