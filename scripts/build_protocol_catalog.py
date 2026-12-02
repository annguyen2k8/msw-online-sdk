#!/usr/bin/env python3
"""Build complete protocol catalog (250 controllers, schemas, events, analysis) from static & runtime evidence."""

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "assets" / "index-1064.js"
PROTO_DIR = ROOT / "protocol"
CTRL_DIR = PROTO_DIR / "controllers"
ANALYSIS_DIR = PROTO_DIR / "analysis"


def extract_balanced_args(text: str, open_paren_idx: int) -> tuple[list[str], int]:
    depth = 0
    in_str = None
    esc = False
    i = open_paren_idx
    args = []
    cur_start = open_paren_idx + 1
    while i < len(text):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch in ("(", "[", "{"):
                depth += 1
            elif ch in (")", "]", "}"):
                depth -= 1
                if depth == 0:
                    arg = text[cur_start:i].strip()
                    if arg or args:
                        args.append(arg)
                    return args, i
            elif ch == "," and depth == 1:
                args.append(text[cur_start:i].strip())
                cur_start = i + 1
        i += 1
    return args, -1


def parse_top_level_object_fields(obj_src: str) -> dict[str, dict]:
    """Extract top-level keys and inferred primitive/expr types from a JS object literal."""
    if not (obj_src.startswith("{") and obj_src.endswith("}")):
        return {}
    inner = obj_src[1:-1]
    fields = {}
    depth = 0
    in_str = None
    esc = False
    parts = []
    start = 0
    for i, ch in enumerate(inner):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch in ("(", "[", "{"):
                depth += 1
            elif ch in (")", "]", "}"):
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append(inner[start:i].strip())
                start = i + 1
    tail = inner[start:].strip()
    if tail:
        parts.append(tail)

    for p in parts:
        if ":" in p:
            k, v = p.split(":", 1)
            k = k.strip().strip('"').strip("'")
            v = v.strip()
            if v in ("!0", "!1", "true", "false"):
                vtype = "boolean"
            elif v in ("null", "void 0"):
                vtype = "nullable"
            elif v.startswith(('"', "'", "`")):
                vtype = "string"
            elif v.startswith("["):
                vtype = "array"
            elif v.startswith("{"):
                vtype = "object"
            elif re.match(r"^-?\d+(\.\d+)?$", v):
                vtype = "number"
            else:
                vtype = "expression"
            fields[k] = {"type": vtype, "nullable": v in ("null", "void 0"), "sample_expr": v[:80]}
        elif re.match(r"^[A-Za-z0-9_$]+$", p):
            fields[p] = {"type": "shorthand_var", "nullable": False, "sample_expr": p}
    return fields


def main() -> None:
    PROTO_DIR.mkdir(parents=True, exist_ok=True)
    CTRL_DIR.mkdir(parents=True, exist_ok=True)
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)

    text = BUNDLE.read_text(encoding="utf-8", errors="replace")
    raw_ctrls = json.loads((ROOT / "discovery" / "ws_controllers.json").read_text())["controllers"]
    ws_ctrls_meta = {c["controller"]: c for c in json.loads((ROOT / "protocol" / "websocket" / "controllers.json").read_text())["controllers"]}
    ws_events = json.loads((ROOT / "protocol" / "websocket" / "events.json").read_text())
    rpc_ver = {c["controller"]: c for c in json.loads((ROOT / "protocol" / "runtime" / "RPC_VERIFICATION.json").read_text())["controllers"]}
    sel_ver = json.loads((ROOT / "evidence" / "LIVE_VERIFIED" / "selective_verification_redacted.json").read_text())["results"]

    call_graph = []
    role_map = {}
    evidence_map = {}
    req_schemas = {}
    resp_schemas = {}

    for c in raw_ctrls:
        name = c["controller"]
        cls = c["minified_class"]
        role = c["role"]
        meta = ws_ctrls_meta[name]
        rv = rpc_ver.get(name, {})
        sv = sel_ver.get(name)

        # Find all call sites: new <cls>(...) OR new <cls> (no parens) OR static a64=<cls>
        paren_matches = list(re.finditer(r"\bnew\s+" + re.escape(cls) + r"\s*\(", text))
        noparen_matches = list(re.finditer(r"\bnew\s+" + re.escape(cls) + r"(?![A-Za-z0-9_$\(])", text))
        table_matches = list(re.finditer(r"static\s+a64\s*=\s*" + re.escape(cls) + r"\b", text))

        call_sites = []
        parsed_fields = {}
        has_callback = False
        param_count = 0
        req_kind = "unknown"
        mapping_completeness = "partial"

        for m in paren_matches:
            args, _ = extract_balanced_args(text, m.end() - 1)
            param_count = max(param_count, len(args))
            arg0 = args[0] if len(args) >= 1 else None
            arg1 = args[1] if len(args) >= 2 else None
            if len(args) == 0:
                req_kind = "null"
                mapping_completeness = "complete"
            elif len(args) == 1:
                if "=>" in arg0 or arg0.startswith("function"):
                    req_kind = "null"
                    has_callback = True
                    mapping_completeness = "complete"
                elif arg0.startswith("{"):
                    req_kind = "object"
                    parsed_fields.update(parse_top_level_object_fields(arg0))
                    mapping_completeness = "complete"
                elif arg0 in ("null", "void 0"):
                    req_kind = "null"
                    mapping_completeness = "complete"
                else:
                    req_kind = "expression"
                    mapping_completeness = "partial"
            else:
                has_callback = True
                if arg0.startswith("{"):
                    req_kind = "object"
                    parsed_fields.update(parse_top_level_object_fields(arg0))
                    mapping_completeness = "complete"
                elif arg0 in ("null", "void 0"):
                    req_kind = "null"
                    mapping_completeness = "complete"
                else:
                    req_kind = "expression"
                    mapping_completeness = "partial"

            call_sites.append({
                "type": "direct_new",
                "offset": m.start(),
                "arg_count": len(args),
                "has_callback": has_callback,
            })

        for m in noparen_matches:
            req_kind = "null" if req_kind == "unknown" else req_kind
            mapping_completeness = "complete"
            call_sites.append({"type": "direct_new_noparen", "offset": m.start(), "arg_count": 0, "has_callback": False})

        for m in table_matches:
            req_kind = "table_query_object"
            mapping_completeness = "partial"
            has_callback = True
            call_sites.append({"type": "table_a64_binding", "offset": m.start(), "arg_count": 2, "has_callback": True})

        # Communication classification
        if name in ("JoinQueueWS", "ActualiseQueueWS", "LeaveQueueWS", "WatchGameWS", "UnwatchGameWS", "GetContactsWS"):
            comm_class = "event-subscription" if name != "GetContactsWS" else "request-response"
        elif has_callback or (sv and sv["status"] == "runtime-response-verified") or rv.get("classification") == "runtime-response-verified":
            comm_class = "request-response"
        elif call_sites and not has_callback:
            comm_class = "fire-and-forget"
        else:
            comm_class = "unknown"

        # Runtime status combining Run #2 + selective 6s run, preserving prior verified status
        ctrl_path = CTRL_DIR / f"{name}.json"
        existing_rec = json.loads(ctrl_path.read_text(encoding="utf-8")) if ctrl_path.exists() else {}
        existing_rt = existing_rec.get("runtime_verification", {})
        existing_status = existing_rt.get("status", "static-only")

        runtime_status = rv.get("classification", "static-only")
        if sv and sv["status"] == "runtime-response-verified":
            runtime_status = "runtime-response-verified"
        if existing_status == "runtime-response-verified":
            runtime_status = "runtime-response-verified"
        elif existing_status == "runtime-invoked" and runtime_status == "static-only":
            runtime_status = "runtime-invoked"

        if comm_class == "unknown":
            existing_comm = existing_rec.get("communication_class", "unknown")
            if existing_comm != "unknown":
                comm_class = existing_comm
            elif runtime_status == "runtime-response-verified":
                comm_class = "request-response"

        existing_req = existing_rec.get("request_schema", {})
        if (
            (existing_req.get("evidence_label") == "runtime-observed" and req_kind != existing_req.get("kind"))
            or (req_kind == "unknown" and existing_req.get("kind", "unknown") != "unknown")
        ):
            request_schema_block = dict(existing_req)
            mapping_completeness = existing_rec.get("mapping_completeness", mapping_completeness)
        else:
            request_schema_block = {
                "kind": req_kind,
                "param_count": param_count,
                "nullable": req_kind == "null",
                "fields": parsed_fields,
                "evidence_label": "runtime-observed" if runtime_status != "static-only" else "static-derived",
            }
            if existing_req.get("fields") and not parsed_fields:
                request_schema_block["fields"] = existing_req["fields"]

        existing_resp = existing_rec.get("response_schema", {})
        response_schema_block = {
            "associated_event": "ApiEvent" if comm_class == "request-response" else ("ContactsEvent" if name == "GetContactsWS" else "SkipEvent|None"),
            "evidence_label": "runtime-response-verified" if runtime_status == "runtime-response-verified" else ("static-derived" if has_callback else "inferred"),
        }
        if isinstance(existing_resp.get("fields"), dict) and existing_resp["fields"]:
            response_schema_block["fields"] = existing_resp["fields"]

        record = {
            "controller": name,
            "minified_class": cls,
            "rpc_method": name,
            "role": role,
            "category": meta["category"],
            "communication_class": comm_class,
            "flags": {
                "skipRateLimit": meta["skipRateLimit"],
                "limitedFunctionality": meta["limitedFunctionality"],
                "closesSession": meta["closesSession"],
                "sensitiveRequest": meta["sensitiveRequest"],
            },
            "source_location": meta["evidence"],
            "call_sites": call_sites,
            "request_schema": request_schema_block,
            "response_schema": response_schema_block,
            "runtime_verification": {
                "status": runtime_status,
                "run2_classification": rv.get("classification", "static-only"),
                "selective_6s_check": sv,
            },
            "mapping_completeness": mapping_completeness,
            "confidence": "high" if runtime_status == "runtime-response-verified" or mapping_completeness == "complete" else "medium",
        }

        ctrl_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        call_graph.append({"controller": name, "minified_class": cls, "role": role, "call_sites": call_sites})
        role_map.setdefault(role, []).append(name)
        evidence_map[name] = {
            "declaration": meta["evidence"],
            "call_site_count": len(call_sites),
            "runtime_status": runtime_status,
            "mapping_completeness": mapping_completeness,
        }
        req_schemas[name] = record["request_schema"]
        resp_schemas[name] = record["response_schema"]

    # Event catalog (47 typed + 9 protocol)
    ue_bindings = {}
    for m in re.finditer(r"ue\(([A-Za-z0-9_$]+)\)", text):
        ue_bindings[m.group(1)] = m.start()

    ev_ver = json.loads((ROOT / "protocol" / "runtime" / "EVENT_VERIFICATION.json").read_text())
    ev_status_map = {e["event_name"]: e["status"] for e in ev_ver["typed_events"]}
    proto_status_map = {e["event_name"]: e["status"] for e in ev_ver["protocol_events"]}

    typed_catalog = []
    for e in ws_events["typed_response_events"]:
        ename = e["event_name"]
        mcls = e["minified_class"]
        typed_catalog.append({
            "event_name": ename,
            "minified_class": mcls,
            "category": "application_typed_event",
            "direction": "S->C",
            "correlation_id_behavior": "integer reqId for ApiEvent/SkipEvent; null for server-push events",
            "has_ue_decorator_handler": mcls in ue_bindings,
            "runtime_status": ev_status_map.get(ename, "unobserved"),
            "source_evidence": e["evidence"],
        })

    proto_catalog = []
    for p in ws_events["protocol_events"]:
        proto_catalog.append({
            "event_name": p,
            "category": "protocol_control_event",
            "direction": "C->S" if p in ("request", "p") else ("bidirectional" if p in ("connect", "disconnect") else "S->C"),
            "runtime_status": proto_status_map.get(p, "unobserved"),
            "source_evidence": "assets/index-1064.js (js class)",
        })

    (PROTO_DIR / "EVENT_CATALOG.json").write_text(
        json.dumps({"typed_events": typed_catalog, "protocol_events": proto_catalog}, indent=2) + "\n",
        encoding="utf-8",
    )
    (PROTO_DIR / "REQUEST_SCHEMAS.json").write_text(json.dumps(req_schemas, indent=2) + "\n", encoding="utf-8")
    (PROTO_DIR / "RESPONSE_SCHEMAS.json").write_text(json.dumps(resp_schemas, indent=2) + "\n", encoding="utf-8")
    (ANALYSIS_DIR / "STATIC_CALL_GRAPH.json").write_text(json.dumps(call_graph, indent=2) + "\n", encoding="utf-8")
    (ANALYSIS_DIR / "CONTROLLER_ROLE_MAP.json").write_text(json.dumps(role_map, indent=2) + "\n", encoding="utf-8")
    (ANALYSIS_DIR / "CONTROLLER_EVIDENCE.json").write_text(json.dumps(evidence_map, indent=2) + "\n", encoding="utf-8")

    # Summary stats
    comm_counts = Counter()
    comp_counts = Counter()
    rt_counts = Counter()
    for f in CTRL_DIR.glob("*.json"):
        rec = json.loads(f.read_text())
        comm_counts[rec["communication_class"]] += 1
        comp_counts[rec["mapping_completeness"]] += 1
        rt_counts[rec["runtime_verification"]["status"]] += 1

    schema_cov = {
        "total_controllers": len(raw_ctrls),
        "mapping_completeness": dict(sorted(comp_counts.items())),
        "communication_classification": dict(sorted(comm_counts.items())),
        "runtime_verification": dict(sorted(rt_counts.items())),
        "typed_events_total": len(typed_catalog),
        "protocol_events_total": len(proto_catalog),
    }
    (ANALYSIS_DIR / "SCHEMA_COVERAGE.json").write_text(json.dumps(schema_cov, indent=2) + "\n", encoding="utf-8")

    # Sync bundled SDK _protocol_data
    bundled_dir = ROOT / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol"
    bundled_ctrl_dir = bundled_dir / "controllers"
    bundled_ctrl_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("EVENT_CATALOG.json", "REQUEST_SCHEMAS.json", "RESPONSE_SCHEMAS.json"):
        (bundled_dir / fname).write_text((PROTO_DIR / fname).read_text(encoding="utf-8"), encoding="utf-8")
    for cf in CTRL_DIR.glob("*.json"):
        (bundled_ctrl_dir / cf.name).write_text(cf.read_text(encoding="utf-8"), encoding="utf-8")

    # Keep discovery/inventory.json protocol_catalog summary consistent
    inv_path = ROOT / "discovery" / "inventory.json"
    if inv_path.exists():
        inv = json.loads(inv_path.read_text(encoding="utf-8"))
        inv["protocol_catalog"] = {
            "total_controllers": schema_cov["total_controllers"],
            "mapping_completeness": {
                "complete": comp_counts.get("complete", 0),
                "partial": comp_counts.get("partial", 0),
                "unresolved": comp_counts.get("unresolved", 0),
            },
            "communication_classification": schema_cov["communication_classification"],
            "combined_runtime_verification": schema_cov["runtime_verification"],
            "artifacts": {
                "request_schemas": "protocol/REQUEST_SCHEMAS.json",
                "response_schemas": "protocol/RESPONSE_SCHEMAS.json",
                "event_catalog": "protocol/EVENT_CATALOG.json",
                "schema_coverage": "protocol/analysis/SCHEMA_COVERAGE.json",
            },
        }
        inv_path.write_text(json.dumps(inv, indent=2) + "\n", encoding="utf-8")

    print("Protocol catalog built:", json.dumps(schema_cov))


if __name__ == "__main__":
    main()
