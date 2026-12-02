#!/usr/bin/env python3
"""Extract architecture, WS controllers, HTTP endpoints, routes, and auth from index-1064.js."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE_PATH = ROOT / "assets" / "index-1064.js"
OUT_DIR = ROOT / "discovery"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    text = BUNDLE_PATH.read_text(encoding="utf-8", errors="replace")

    # 1. Extract WS RPC controllers: var X=class extends _{role="...";controller="...";...}
    ctrl_pattern = re.compile(
        r'(?:var\s+)?([A-Za-z0-9_$]+)\s*=\s*class\s+extends\s+_\s*\{([^}]*)\}'
    )
    controllers = []
    for m in ctrl_pattern.finditer(text):
        var_name, body = m.group(1), m.group(2)
        role_m = re.search(r'role\s*=\s*"([^"]+)"', body)
        ctrl_m = re.search(r'controller\s*=\s*"([^"]+)"', body)
        skip_rl = "skipRateLimit" in body
        controllers.append({
            "minified_class": var_name,
            "role": role_m.group(1) if role_m else None,
            "controller": ctrl_m.group(1) if ctrl_m else None,
            "skipRateLimit": skip_rl,
            "body": body.strip(),
            "offset": m.start(),
        })

    # Also find the base class `_` definition
    base_m = re.search(r'var\s+_\s*=\s*class\s*\{[^}]+\};', text)
    base_class = base_m.group(0) if base_m else None

    (OUT_DIR / "ws_controllers.json").write_text(
        json.dumps({"base_class": base_class, "count": len(controllers), "controllers": controllers}, indent=2),
        encoding="utf-8",
    )

    # 2. Extract fe class (server topology)
    fe_start = text.find("var fe=class{")
    fe_end = text.find("};var Ia=", fe_start)
    fe_code = text[fe_start:fe_end + 2] if fe_start != -1 and fe_end != -1 else ""
    (OUT_DIR / "fe_topology.js").write_text(fe_code, encoding="utf-8")

    # 3. Extract js class (Socket.IO manager) and y class (API dispatcher)
    js_start = text.find("var Em=class extends Z{")
    js_end = text.find("var y=class{", js_start)
    y_end = text.find("};var ", js_end + 12)
    # Find a safe boundary after y
    ws_mgr_code = text[js_start:js_end + 2500] if js_start != -1 else ""
    (OUT_DIR / "ws_manager_snippet.js").write_text(ws_mgr_code, encoding="utf-8")

    # 4. Extract u class (auth/session)
    u_start = text.find("static b62;static b63;")
    u_snippet = text[max(0, u_start - 300):u_start + 3500] if u_start != -1 else ""
    (OUT_DIR / "auth_snippet.js").write_text(u_snippet, encoding="utf-8")

    # 5. Extract SPA routes (this.f57)
    f57_pos = text.find("this.f57")
    routes_snippet = text[max(0, f57_pos - 500):f57_pos + 12000] if f57_pos != -1 else ""
    (OUT_DIR / "routes_snippet.js").write_text(routes_snippet, encoding="utf-8")

    # 6. Extract HTTP call patterns (jQuery.ajax, $.ajax, $.get, $.post, XMLHttpRequest, fetch)
    http_matches = []
    for pat_name, pat in [
        ("jquery_ajax", r'(?:jQuery|\$)\.ajax\s*\(\s*\{[^}]{0,400}\}'),
        ("jquery_get_post", r'(?:jQuery|\$)\.(?:get|post|getJSON)\s*\([^)]{0,300}\)'),
        ("xhr_open", r'\.open\s*\(\s*["\'](?:GET|POST|PUT|DELETE|PATCH|HEAD)["\'][^)]{0,300}\)'),
        ("action_attr", r'action\s*:\s*["\'][^"\']+["\']'),
    ]:
        for m in re.finditer(pat, text):
            http_matches.append({
                "pattern": pat_name,
                "match": m.group(0),
                "offset": m.start(),
            })

    (OUT_DIR / "http_calls_raw.json").write_text(
        json.dumps({"count": len(http_matches), "matches": http_matches}, indent=2),
        encoding="utf-8",
    )

    print(f"Extracted {len(controllers)} WS controllers, {len(http_matches)} HTTP call patterns.")
    print(f"fe_topology.js len={len(fe_code)}, ws_manager_snippet.js len={len(ws_mgr_code)}, routes_snippet.js len={len(routes_snippet)}")


if __name__ == "__main__":
    main()
