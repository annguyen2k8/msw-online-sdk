#!/usr/bin/env python3
"""Build normalized JSON artifacts and inventory.json from extracted reconnaissance data."""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMESTAMP = "2026-11-26T18:12:00Z"


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def save_json(rel: str, data) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def categorize_controller(name: str, role: str) -> str:
    n = name.lower()
    if role == "chat":
        return "chat"
    if role == "game":
        return "gameplay"
    if role == "watcher":
        return "spectator_and_queue"
    if role == "hint":
        return "hints"
    if any(k in n for k in ["auth", "login", "register", "password", "session", "2fa", "account", "delete"]):
        return "auth_and_account"
    if any(k in n for k in ["market", "trade", "exchange", "price", "item", "craft", "equipment", "nft", "gem", "coin", "wallet", "invoice", "withdraw", "shop", "premium", "buy", "sell"]):
        return "economy_and_payments"
    if any(k in n for k in ["arena", "duel", "pvp", "lobby", "champ", "royale", "event", "quest"]):
        return "competitive_and_events"
    if any(k in n for k in ["rank", "leader", "best", "stat", "mastery", "winstreak", "endurance", "achievement", "news", "online", "player", "user", "profile", "friend"]):
        return "profiles_and_leaderboards"
    if any(k in n for k in ["admin", "ban", "anticheat", "cheat", "report", "mod"]):
        return "moderation_and_admin"
    return "general"


def main() -> None:
    ws_ctrls_raw = load_json("discovery/ws_controllers.json")["controllers"]
    callsites = load_json("discovery/ws_controller_callsites.json")
    ws_events_raw = load_json("discovery/ws_events.json")["events"]
    spa_routes_raw = load_json("discovery/spa_routes.json")["routes"]
    enums_raw = load_json("discovery/enums.json")["enums"]
    auth_sample = load_json("evidence/LIVE_VERIFIED/authorize_redacted.json")

    # 1. Parse server topology from fe_topology.js
    fe_text = (ROOT / "discovery" / "fe_topology.js").read_text(encoding="utf-8")
    prod_block = fe_text[fe_text.find("production:{"):fe_text.find("},development:{")]
    node_pattern = re.compile(r'([a-z0-9]+):\{([^}]+)\}')
    nodes = []
    for m in node_pattern.finditer(prod_block):
        node_id, body = m.group(1), m.group(2)
        role_m = re.search(r'role:"([^"]+)"', body)
        port_m = re.search(r'port:(\d+)', body)
        country_m = re.search(r'country:"([^"]+)"', body)
        name_m = re.search(r'name:"([^"]+)"', body)
        cont_m = re.search(r'continent:"([^"]+)"', body)
        nodes.append({
            "id": node_id,
            "hostname": f"{node_id}.minesweeper.online",
            "role": role_m.group(1) if role_m else None,
            "port": int(port_m.group(1)) if port_m else None,
            "country": country_m.group(1) if country_m else None,
            "name": name_m.group(1) if name_m else None,
            "continent": cont_m.group(1) if cont_m else None,
        })

    topology = {
        "generated_at": TIMESTAMP,
        "source": "assets/index-1064.js (fe.a93.production)",
        "total_nodes": len(nodes),
        "roles": dict(Counter(n["role"] for n in nodes)),
        "nodes": nodes,
    }
    save_json("protocol/websocket/topology.json", topology)

    # 2. HTTP Endpoints
    http_endpoints = [
        {
            "id": "http-home",
            "method": "GET",
            "url": "https://minesweeper.online/",
            "path": "/",
            "category": "document_ssr",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "text/html; charset=utf-8",
            "evidence": ["evidence/LIVE_VERIFIED/homepage.html", "evidence/LIVE_VERIFIED/homepage_headers.txt"],
            "notes": "Serves main HTML document with SSR #homepage block, inline /authorize bootstrap, and SPA shell.",
        },
        {
            "id": "http-spa-fallback",
            "method": "GET",
            "url": "https://minesweeper.online/<spa-route>",
            "path": "/<spa-route>",
            "category": "spa_shell",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "text/html; charset=utf-8",
            "evidence": ["assets/index-1064.js (r202)", "curl probe on /new-game, /ranking, /help/gameplay, /logout"],
            "notes": "Returns 30,555-byte SPA shell HTML for client-side routes.",
        },
        {
            "id": "http-authorize",
            "method": "GET",
            "url": "https://minesweeper.online/authorize",
            "path": "/authorize",
            "category": "authentication_bootstrap",
            "query_params": ["s (session token)", "d (device id _di)", "f (client fingerprint: lang_tz_sw_sh_ow_oh_iw_ih_dpr)"],
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "application/json; charset=utf-8",
            "sets_cookie": "connect.sid (HttpOnly)",
            "evidence": ["evidence/LIVE_VERIFIED/homepage.html (inline script 0)", "evidence/LIVE_VERIFIED/authorize_redacted.json", "evidence/LIVE_VERIFIED/authorize_headers.txt"],
            "notes": "Bootstraps guest or authenticated session, issues Socket.IO ticket and session token.",
        },
        {
            "id": "http-ping-root",
            "method": "GET",
            "url": "https://minesweeper.online/ping",
            "path": "/ping",
            "category": "healthcheck",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "text/html; charset=utf-8",
            "response_body": "OK",
            "evidence": ["curl probe on https://minesweeper.online/ping"],
        },
        {
            "id": "http-ping-subdomain",
            "method": "GET",
            "url": "https://<node>.minesweeper.online/ping",
            "path": "/ping",
            "category": "latency_and_healthcheck",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "text/html; charset=utf-8",
            "response_body": "OK",
            "evidence": ["assets/index-1064.js (ps.h39)", "curl probes on main1, assist1, watcher1, chat1, hint1, lon2, new1, tok2 (200 OK); http1 (301 -> minesweeper.online/ping)"],
        },
        {
            "id": "http-socketio-polling",
            "method": "GET/POST",
            "url": "https://<node>.minesweeper.online/mine-websocket/?EIO=4&transport=polling",
            "path": "/mine-websocket/",
            "category": "realtime_transport",
            "query_params": ["EIO=4", "transport=polling|websocket", "sid (subsequent requests)"],
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "content_type": "text/plain; charset=UTF-8",
            "evidence": ["assets/index-1064.js (js.c176)", "evidence/LIVE_VERIFIED/socketio_handshake_headers.txt"],
        },
        {
            "id": "http-robots",
            "method": "GET",
            "url": "https://minesweeper.online/robots.txt",
            "path": "/robots.txt",
            "category": "metadata",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "evidence": ["evidence/LIVE_VERIFIED/robots.txt", "evidence/LIVE_VERIFIED/robots_headers.txt"],
        },
        {
            "id": "http-sitemap",
            "method": "GET",
            "url": "https://minesweeper.online/sitemap.xml",
            "path": "/sitemap.xml",
            "category": "metadata",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "evidence": ["evidence/LIVE_VERIFIED/sitemap.xml", "evidence/LIVE_VERIFIED/sitemap_headers.txt"],
        },
        {
            "id": "http-manifest",
            "method": "GET",
            "url": "https://minesweeper.online/img/manifest/en.webmanifest",
            "path": "/img/manifest/en.webmanifest",
            "category": "pwa_manifest",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "evidence": ["assets/en.webmanifest"],
        },
        {
            "id": "http-browserconfig",
            "method": "GET",
            "url": "https://minesweeper.online/img/icons2/browserconfig.xml",
            "path": "/img/icons2/browserconfig.xml",
            "category": "metadata",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "evidence": ["assets/browserconfig.xml"],
        },
        {
            "id": "http-static-bundles",
            "method": "GET",
            "url": "https://minesweeper.online/js/{vendor,en,index}-1064.js & /css/styles-1064.css",
            "path": "/js/*-1064.js, /css/styles-1064.css",
            "category": "static_assets",
            "auth_required": False,
            "status": "verified",
            "confidence": "high",
            "observed_status": 200,
            "evidence": ["assets/vendor-1064.js", "assets/en-1064.js", "assets/index-1064.js", "assets/styles-1064.css"],
        },
    ]
    save_json("protocol/http-api/endpoints.json", {
        "generated_at": TIMESTAMP,
        "count": len(http_endpoints),
        "endpoints": http_endpoints,
    })

    # 3. WebSocket Controllers
    enriched_ctrls = []
    for c in ws_ctrls_raw:
        name = c["controller"]
        cs = callsites.get(name, [])
        inferred_keys = sorted({k for item in cs for k in item.get("keys", [])})
        enriched_ctrls.append({
            "controller": name,
            "role": c["role"],
            "category": categorize_controller(name, c["role"]),
            "skipRateLimit": c["skipRateLimit"],
            "limitedFunctionality": "limitedFunctionality" in c["body"],
            "closesSession": "closesSession" in c["body"],
            "sensitiveRequest": "sensitiveRequest" in c["body"],
            "observed_request_keys": inferred_keys,
            "callsite_count": len(cs),
            "status": "discovered",
            "confidence": "high",
            "evidence": f"assets/index-1064.js@{c['offset']}",
        })
    save_json("protocol/websocket/controllers.json", {
        "generated_at": TIMESTAMP,
        "count": len(enriched_ctrls),
        "by_role": dict(Counter(c["role"] for c in enriched_ctrls)),
        "by_category": dict(Counter(c["category"] for c in enriched_ctrls)),
        "controllers": enriched_ctrls,
    })

    # 4. WebSocket Events
    enriched_events = []
    for ev in ws_events_raw:
        enriched_events.append({
            "event_name": ev["event_name"],
            "minified_class": ev["minified_class"],
            "status": "discovered",
            "confidence": "high",
            "evidence": "assets/index-1064.js (class extends Z)",
        })
    save_json("protocol/websocket/events.json", {
        "generated_at": TIMESTAMP,
        "protocol_events": [
            "connect", "disconnect", "connect_error", "authorized",
            "session_revoked", "server_error", "response", "request", "p",
        ],
        "typed_response_events_count": len(enriched_events),
        "typed_response_events": enriched_events,
    })

    # 5. Routes
    sitemap_text = (ROOT / "evidence" / "LIVE_VERIFIED" / "sitemap.xml").read_text(encoding="utf-8")
    sitemap_urls = re.findall(r"<loc>(.*?)</loc>", sitemap_text)
    route_entries = []
    for rt in spa_routes_raw:
        params = re.findall(r"\{([^}]+)\}|\*([^*]+)\*", rt)
        param_names = [p[0] or p[1] for p in params]
        route_entries.append({
            "pattern": "/" + rt if rt else "/",
            "parameters": param_names,
            "is_admin_or_internal": any(k in rt for k in ["admin", "ipdata", "device/", "anti-cheat-log", "market-log", "duplicates", "test", "royale-admin"]),
            "status": "discovered",
            "confidence": "high",
            "evidence": "assets/index-1064.js (r202)",
        })
    save_json("protocol/routers/routes.json", {
        "generated_at": TIMESTAMP,
        "spa_route_count": len(route_entries),
        "sitemap_url_count": len(sitemap_urls),
        "routes": route_entries,
    })

    # 6. Schemas
    schemas = {
        "generated_at": TIMESTAMP,
        "authorize_response": {
            "source": "evidence/LIVE_VERIFIED/authorize_redacted.json",
            "fields": {k: type(v).__name__ for k, v in auth_sample.items()},
            "user_fields": {k: type(v).__name__ for k, v in auth_sample.get("user", {}).items()},
        },
        "ws_request_frame": {
            "event": "request",
            "payload_tuple": ["controller: string", "req: object|null", "reqId: number (0 or 1000..10000)", "clientVersion: number (1064)"],
            "source": "assets/index-1064.js (js.e46)",
        },
        "ws_response_frame": {
            "event": "response",
            "payload_tuple": ["reqId: number", "handlerName: string (ApiEvent|SkipEvent|<EventName>)", "payload: array"],
            "source": "assets/index-1064.js (js.c176)",
        },
        "enums": enums_raw,
    }
    save_json("protocol/schemas/schemas.json", schemas)

    # 7. Master inventory.json (preserve independently maintained runtime_verification & protocol_catalog)
    inv_path = ROOT / "discovery" / "inventory.json"
    existing_inv = json.loads(inv_path.read_text(encoding="utf-8")) if inv_path.exists() else {}
    inventory = {
        "target": "https://minesweeper.online/",
        "generated_at": TIMESTAMP,
        "client_build": 1064,
        "summary": {
            "http_endpoints": len(http_endpoints),
            "ws_rpc_controllers": len(enriched_ctrls),
            "ws_typed_events": len(enriched_events),
            "ws_protocol_events": 9,
            "spa_routes": len(route_entries),
            "sitemap_urls": len(sitemap_urls),
            "server_nodes": len(nodes),
            "compiled_enums": len(enums_raw),
        },
        "artifacts": {
            "http_endpoints": "protocol/http-api/endpoints.json",
            "ws_controllers": "protocol/websocket/controllers.json",
            "ws_events": "protocol/websocket/events.json",
            "server_topology": "protocol/websocket/topology.json",
            "routes": "protocol/routers/routes.json",
            "schemas": "protocol/schemas/schemas.json",
        },
    }
    for preserved_key in ("runtime_verification", "protocol_catalog"):
        if preserved_key in existing_inv:
            inventory[preserved_key] = existing_inv[preserved_key]
    save_json("discovery/inventory.json", inventory)
    print("Built all JSON artifacts successfully:", json.dumps(inventory["summary"]))


if __name__ == "__main__":
    main()
