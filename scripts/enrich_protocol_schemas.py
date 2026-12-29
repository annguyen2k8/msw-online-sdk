#!/usr/bin/env python3
"""Enrich EVENT_CATALOG.json and Fetch*TableWS.json from static bundle analysis.

Offline, deterministic script that reads ``assets/index-1064.js``, updates:
- ``protocol/EVENT_CATALOG.json`` (adds ``payload_schema`` to all 47 typed events)
- ``protocol/controllers/Fetch*TableWS.json`` (adds ``table_query_wrapper_fields``,
  ``table_params_fields``, and ``binding`` to all 15 table controllers)

and mirrors every modified file byte-for-byte into
``src/minesweeper_sdk/_protocol_data/protocol/``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "assets" / "index-1064.js"
PROTO_DIR = ROOT / "protocol"
BUNDLED_PROTO_DIR = ROOT / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol"
CTRL_DIR = PROTO_DIR / "controllers"
BUNDLED_CTRL_DIR = BUNDLED_PROTO_DIR / "controllers"

TABLE_QUERY_WRAPPER_FIELDS = ["url", "dataType", "params", "limit", "offset"]

_JS_BUILTIN_MEMBERS = frozenset(
    {
        "concat",
        "every",
        "filter",
        "find",
        "findIndex",
        "forEach",
        "includes",
        "indexOf",
        "join",
        "length",
        "map",
        "pop",
        "push",
        "reduce",
        "reverse",
        "shift",
        "slice",
        "some",
        "sort",
        "splice",
        "toString",
        "unshift",
    }
)


def _extract_balanced(text: str, start_idx: int, open_ch: str, close_ch: str) -> str:
    """Extract a balanced delimiter block (including outer delimiters) from JS source."""
    if start_idx < 0 or start_idx >= len(text) or text[start_idx] != open_ch:
        return ""
    depth = 0
    in_str: str | None = None
    esc = False
    for i in range(start_idx, len(text)):
        ch = text[i]
        if in_str is not None:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[start_idx : i + 1]
    return ""


def _split_top_level_comma(inner: str) -> list[str]:
    """Split a JS literal interior on top-level commas."""
    parts: list[str] = []
    depth = 0
    in_str: str | None = None
    esc = False
    start = 0
    for i, ch in enumerate(inner):
        if in_str is not None:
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
                piece = inner[start:i].strip()
                if piece:
                    parts.append(piece)
                start = i + 1
    tail = inner[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_object_keys(obj_src: str) -> list[str]:
    """Extract top-level property names from a JS object literal, skipping spreads."""
    if not (obj_src.startswith("{") and obj_src.endswith("}")):
        return []
    keys: list[str] = []
    for part in _split_top_level_comma(obj_src[1:-1]):
        if part.startswith("..."):
            continue
        if ":" in part:
            raw_key = part.split(":", 1)[0].strip().strip('"').strip("'")
            if re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", raw_key) and raw_key not in keys:
                keys.append(raw_key)
        elif re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", part) and part not in keys:
            keys.append(part)
    return keys


def _extract_return_object_keys(fn_body: str) -> list[str]:
    """Extract union of keys from all top-level `return { ... }` / ternary objects in g174()."""
    keys: list[str] = []
    for m in re.finditer(r"return\b", fn_body):
        pos = m.end()
        while pos < len(fn_body):
            brace = fn_body.find("{", pos)
            if brace == -1:
                break
            semi = fn_body.find(";", pos)
            if semi != -1 and semi < brace:
                break
            block = _extract_balanced(fn_body, brace, "{", "}")
            for key in _parse_object_keys(block):
                if key not in keys:
                    keys.append(key)
            pos = brace + len(block)
    return keys


def _extract_event_payload_schema(js: str, event_name: str, minified_class: str) -> dict[str, Any]:
    """Extract static payload_schema from the ue(<mcls>) decorator handler in bundle JS."""
    if event_name == "ApiEvent":
        return {
            "shape": "list",
            "observed_fields": ["result"],
            "handler_signature": "response:[reqId,'ApiEvent',[result]]",
            "evidence_label": "static-derived",
        }

    ue_match = re.search(rf"([$\w]+)=\[ue\({re.escape(minified_class)}\)\]", js)
    if ue_match is None:
        return {
            "shape": "unknown",
            "observed_fields": [],
            "handler_signature": f"ue({minified_class}):unresolved",
            "evidence_label": "static-derived",
        }

    ue_var = ue_match.group(1)
    ce_match = re.search(rf'ce\([$\w]+,\d+,"([$\w]+)",{re.escape(ue_var)},([$\w]+)\)', js)
    if ce_match is None:
        return {
            "shape": "unknown",
            "observed_fields": [],
            "handler_signature": f"ue({minified_class}):unbound",
            "evidence_label": "static-derived",
        }

    method_name, target_cls = ce_match.group(1), ce_match.group(2)
    win_start = max(0, ce_match.start() - 40_000)
    window = js[win_start : ce_match.start()]
    meth_matches = list(re.finditer(rf"static\s+{re.escape(method_name)}\s*\(", window))
    if not meth_matches:
        return {
            "shape": "unknown",
            "observed_fields": [],
            "handler_signature": f"{target_cls}.{method_name}(?)",
            "evidence_label": "static-derived",
        }

    last = meth_matches[-1]
    paren_idx = last.end() - 1
    params = _extract_balanced(window, paren_idx, "(", ")")
    brace_idx = window.find("{", paren_idx + len(params))
    body = _extract_balanced(window, brace_idx, "{", "}") if brace_idx != -1 else ""

    schema: dict[str, Any]
    array_match = re.fullmatch(r"\(\[([^\]]*)\]\)", params)
    if array_match is not None:
        observed = [tok.strip() for tok in array_match.group(1).split(",") if tok.strip()]
        accessed: list[str] = []
        for var in observed:
            for pm in re.finditer(rf"(?<![\w$.]){re.escape(var)}\.([A-Za-z_]\w*)\b", body):
                prop = pm.group(1)
                if prop in _JS_BUILTIN_MEMBERS:
                    continue
                ref = f"{var}.{prop}"
                if ref not in accessed:
                    accessed.append(ref)
        schema = {
            "shape": "list",
            "observed_fields": observed,
            "handler_signature": f"{target_cls}.{method_name}{params}",
            "evidence_label": "static-derived",
        }
        if accessed:
            schema["accessed_fields"] = accessed
    else:
        schema = {
            "shape": "unknown",
            "observed_fields": [],
            "handler_signature": f"{target_cls}.{method_name}{params}",
            "evidence_label": "static-derived",
        }
    return schema


def _extract_table_params(js: str, minified_class: str, call_sites: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Extract binding style and g174()/callsite params keys for a Fetch*TableWS controller."""
    params_fields: list[str] = []

    def _merge(keys: list[str]) -> None:
        for key in keys:
            if key not in params_fields:
                params_fields.append(key)

    static_hits = list(re.finditer(rf"static\s+a64={re.escape(minified_class)}\b", js))
    p_hits = list(re.finditer(rf'P\([$\w]+,"a64",{re.escape(minified_class)}\)', js))
    direct_hits = list(re.finditer(rf"\bnew\s+{re.escape(minified_class)}\s*\(", js))

    for hit in static_hits:
        fwd = js[hit.start() : hit.start() + 25_000]
        gm = re.search(r"static\s+g174\s*\(", fwd)
        if gm is None:
            continue
        bstart = fwd.find("{", gm.end())
        body = _extract_balanced(fwd, bstart, "{", "}")
        _merge(_extract_return_object_keys(body))

    for hit in p_hits:
        bwd = js[max(0, hit.start() - 20_000) : hit.start()]
        gms = list(re.finditer(r"static\s+g174\s*\(", bwd))
        if not gms:
            continue
        last = gms[-1]
        bstart = bwd.find("{", last.end())
        body = _extract_balanced(bwd, bstart, "{", "}")
        _merge(_extract_return_object_keys(body))

    for hit in direct_hits:
        paren = hit.end() - 1
        args_block = _extract_balanced(js, paren, "(", ")")
        pm = re.search(r"\bparams\s*:\s*\{", args_block)
        if pm is not None:
            obj_start = args_block.find("{", pm.start())
            obj_src = _extract_balanced(args_block, obj_start, "{", "}")
            _merge(_parse_object_keys(obj_src))

    cs_types = {cs.get("type") for cs in call_sites}
    if "direct_new" in cs_types or (direct_hits and not static_hits):
        binding = "direct_callsite"
    elif static_hits:
        binding = "table_a64_binding"
    elif p_hits:
        binding = "P_a64_binding"
    else:
        binding = "unresolved"

    return binding, params_fields


def _write_and_mirror(src_path: Path, mirror_path: Path, data: dict[str, Any]) -> None:
    """Serialize JSON deterministically and mirror byte-for-byte."""
    encoded = json.dumps(data, indent=2) + "\n"
    src_path.write_text(encoded, encoding="utf-8")
    mirror_path.parent.mkdir(parents=True, exist_ok=True)
    mirror_path.write_bytes(src_path.read_bytes())


def main() -> None:
    js = BUNDLE.read_text(encoding="utf-8")

    # 1. Enrich EVENT_CATALOG.json
    ec_path = PROTO_DIR / "EVENT_CATALOG.json"
    ec_mirror = BUNDLED_PROTO_DIR / "EVENT_CATALOG.json"
    event_catalog: dict[str, Any] = json.loads(ec_path.read_text(encoding="utf-8"))
    typed_events: list[dict[str, Any]] = event_catalog["typed_events"]
    for ev in typed_events:
        ev["payload_schema"] = _extract_event_payload_schema(
            js,
            str(ev["event_name"]),
            str(ev["minified_class"]),
        )
    _write_and_mirror(ec_path, ec_mirror, event_catalog)

    # 2. Enrich all Fetch*TableWS.json files
    table_files = sorted(CTRL_DIR.glob("Fetch*TableWS.json"))
    for tf in table_files:
        rec: dict[str, Any] = json.loads(tf.read_text(encoding="utf-8"))
        binding, params_fields = _extract_table_params(
            js,
            str(rec["minified_class"]),
            list(rec.get("call_sites", [])),
        )
        rec["table_query_wrapper_fields"] = list(TABLE_QUERY_WRAPPER_FIELDS)
        rec["table_params_fields"] = params_fields
        rec["binding"] = binding
        _write_and_mirror(tf, BUNDLED_CTRL_DIR / tf.name, rec)

    print(
        f"Enriched {len(typed_events)} typed events in EVENT_CATALOG.json "
        f"and {len(table_files)} Fetch*TableWS controller schemas."
    )


if __name__ == "__main__":
    main()
