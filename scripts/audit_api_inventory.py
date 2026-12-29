#!/usr/bin/env python3
"""Generate Phase 1 (M31) full API inventory, evidence gap, event, and drift audit.

Offline and deterministic by default. Pass --check-live-build to perform a read-only
check against the live minesweeper.online homepage and main index-{build}.js bundle.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from minesweeper_sdk.events.models import EVENT_DOMAIN_MAP  # noqa: E402
from minesweeper_sdk.models import SafetyClass  # noqa: E402
from minesweeper_sdk.schemas.loader import SchemaLoader  # noqa: E402

BASELINE_BUILD = 1064
DEFAULT_DISCOVERY_OBSERVATION: dict[str, Any] = {
    "observed_date": "2026-12-29",
    "baseline_build": BASELINE_BUILD,
    "live_build": 1089,
    "source": "read-only GET https://minesweeper.online/ and /js/index-1089.js",
    "baseline_controllers": 250,
    "live_controllers": 254,
    "baseline_typed_events": 47,
    "live_typed_events": 47,
    "added_controllers": [
        {
            "controller": "AdminGetSameIpsWS",
            "role": "main",
            "candidate_safety": "Administrative",
            "request_fields": ["userId", "countOnly"],
            "notes": "Moderation/admin duplicate-IP lookup; permanently excluded from SDK wrappers.",
        },
        {
            "controller": "GetAllTalentsWS",
            "role": "main",
            "candidate_safety": "PublicReadOnly",
            "request_fields": ["page"],
            "notes": "Paginated talents catalog lookup observed in index-1089.js.",
        },
        {
            "controller": "GetGuessesWS",
            "role": "hint",
            "candidate_safety": "PublicReadOnly",
            "request_fields": ["gameId"],
            "response_fields": ["guesses", "guessCalculationMs"],
            "notes": "Hint/analyzer guess breakdown for a gameId observed in index-1089.js.",
        },
        {
            "controller": "GetWinChanceWS",
            "role": "hint",
            "candidate_safety": "PublicReadOnly",
            "request_fields": ["gameId"],
            "response_fields": ["probability"],
            "notes": "Hint/analyzer win probability lookup for a gameId observed in index-1089.js.",
        },
    ],
    "removed_controllers": [],
    "role_changes": [],
    "added_typed_events": [],
    "removed_typed_events": [],
    "policy": (
        "Keep canonical protocol/ at build 1064 (250 controllers) during Phases 1-2 so existing "
        "invariants and msw-market-agent remain green; coordinate build-1089 catalog refresh in Phase 3."
    ),
}

# Exact wave & risk assignments for the 26 unwrapped safe controllers (build 1064).
UNWRAPPED_SAFE_PLAN: dict[str, dict[str, str]] = {
    "GetBestOfferTradeWS": {"wave": "2A", "risk": "safe_read", "notes": "Best offer price lookup."},
    "GetNewTradeDataWS": {"wave": "2A", "risk": "safe_read", "notes": "New trade category metadata."},
    "GetNewExchangeDataWS": {"wave": "2A", "risk": "safe_read", "notes": "New exchange buyer metadata."},
    "GetWorthGraphDataWS": {"wave": "2A", "risk": "safe_read", "notes": "Account/user net-worth time series."},
    "GetRatesGraphDataWS": {"wave": "2A", "risk": "safe_read", "notes": "Market item/currency rates time series."},
    "GetBurnDataWS": {"wave": "2A", "risk": "safe_read", "notes": "Item burn preview/metadata."},
    "GetEmcDataWS": {"wave": "2A", "risk": "safe_read", "notes": "EMC overview data."},
    "GetNftWS": {
        "wave": "2A",
        "risk": "caution_flag",
        "notes": "Default isUpdate=False; isUpdate=True may refresh/mutate backend token cache.",
    },
    "GetRecapWS": {"wave": "2A", "risk": "safe_read", "notes": "Annual user recap lookup."},
    "GetInitiationDataWS": {"wave": "2A", "risk": "safe_read", "notes": "Static/public initiation metadata."},
    "FetchChampBestResultTableWS": {"wave": "2B", "risk": "safe_read", "notes": "Paginated table (partial schema)."},
    "FetchLevelStatTableWS": {"wave": "2B", "risk": "safe_read", "notes": "Paginated table (partial schema)."},
    "FetchNftTableWS": {"wave": "2B", "risk": "safe_read", "notes": "Paginated table (partial schema)."},
    "FetchChatMessageTableWS": {"wave": "2B", "risk": "safe_read", "notes": "Paginated table (partial schema)."},
    "GetChampLobbiesWS": {"wave": "2C", "risk": "safe_read", "notes": "Championship lobbies lookup."},
    "GetGameSeriesWS": {"wave": "2C", "risk": "safe_read", "notes": "Game series lookup."},
    "GetHauntedBoardsWS": {"wave": "2C", "risk": "safe_read", "notes": "Haunted event boards lookup."},
    "GetGlobalQuestPositionsWS": {"wave": "2C", "risk": "safe_read", "notes": "Session-scoped global quest ranks."},
    "GetSendFriendQuestDataWS": {"wave": "2C", "risk": "safe_read", "notes": "Session-scoped friend quest preview."},
    "GetWheelDataWS": {"wave": "2C", "risk": "safe_read", "notes": "Session-scoped wheel state lookup."},
    "CheckChampRewardIssuedWS": {"wave": "2C", "risk": "safe_read", "notes": "Returns boolean isIssued flag."},
    "GetWatchersWS": {
        "wave": "2C",
        "risk": "event_driven",
        "notes": "role=game fire-and-forget; server emits GameWatchersEvent.",
    },
    "LoadMoreWS": {
        "wave": "2C",
        "risk": "event_driven",
        "notes": "role=chat fire-and-forget; server emits ChatLoadMoreEvent.",
    },
    "CheckArenaFinishedWS": {
        "wave": "caution",
        "risk": "side_effect_caution",
        "notes": "Called alongside FinishArenaWS when gameNumber >= r.games; do not auto-invoke on live account.",
    },
    "CheckEventCompensationWS": {
        "wave": "caution",
        "risk": "side_effect_caution",
        "notes": "Callback receives {comp} and opens compensation dialog; do not auto-invoke on live account.",
    },
    "CheckPvpSeasonRewardWS": {
        "wave": "caution",
        "risk": "side_effect_caution",
        "notes": "Callback receives {pvpSeasonReward, operation} and opens reward dialog; do not auto-invoke.",
    },
}

# Static-code classification for all 16 Unknown safety controllers (index-1064.js).
UNKNOWN_SAFETY_AUDIT: dict[str, dict[str, Any]] = {
    "AnalyseBoardWS": {
        "reclassification_candidate": "PublicReadOnly/SessionScoped",
        "bucket": "read_bootstrap_sync_candidate",
        "request_fields": ["gameId"],
        "response_fields": ["gameId", "hint", "lastClick"],
        "notes": "Hint-role board analyzer request; does not mutate game state.",
    },
    "InitBillingWS": {
        "reclassification_candidate": "SessionScoped",
        "bucket": "read_bootstrap_sync_candidate",
        "request_fields": [],
        "response_fields": [
            "rates",
            "ratesYesterday",
            "userScore",
            "userExp",
            "userItems",
            "bonuses",
            "premiumTo",
            "specialOffers",
        ],
        "notes": "Billing dialog bootstrap read; null request payload. Verify side-effects before wrapping.",
    },
    "SyncLobbyStateWS": {
        "reclassification_candidate": "PublicReadOnly/SessionScoped",
        "bucket": "read_bootstrap_sync_candidate",
        "request_fields": ["code"],
        "response_fields": ["lobby", "player1InGame", "player2InGame"],
        "notes": "skipRateLimit=True lobby state poll.",
    },
    "InitChatWS": {
        "reclassification_candidate": "SessionScoped",
        "bucket": "read_bootstrap_sync_candidate",
        "request_fields": ["generalChannels", "needNotesChannel"],
        "response_fields": ["InitChatEvent"],
        "notes": "role=chat fire-and-forget bootstrap; server pushes InitChatEvent.",
    },
    "ConfirmExchangeWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["exchangeData"],
        "notes": "High-risk financial mutation; Unknown only because prefix 'Confirm' is absent from loader heuristics.",
    },
    "MakeVipPurchaseWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["coins", "itemType", "itemAmount", "slotId", "isDiscount"],
        "notes": "High-risk VIP shop purchase mutation.",
    },
    "ChangeShopGemWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["slotId", "mod"],
        "notes": "Shop slot mutation.",
    },
    "ChangeShopPropertyWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["slotId", "mod"],
        "notes": "Shop slot mutation.",
    },
    "ChangeEventShopGemWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["slotId", "mod"],
        "notes": "Event shop slot mutation.",
    },
    "ChangeEventShopPropertyWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["slotId", "mod"],
        "notes": "Event shop slot mutation.",
    },
    "ChangeSpecialOfferProductWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["specialOfferId", "product"],
        "notes": "Special offer product mutation.",
    },
    "NewGameWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["expression"],
        "notes": "role=game fire-and-forget; starts a new gameplay session.",
    },
    "GameClickWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["expression"],
        "notes": "role=game fire-and-forget; submits board click.",
    },
    "ChangeLobbyWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["code", "champId", "champSlot"],
        "notes": "Modifies championship lobby assignment.",
    },
    "DeleteFriendQuestWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["questId"],
        "notes": "Deletes a friend quest.",
    },
    "DowngradeQuestWS": {
        "reclassification_candidate": "StateChanging",
        "bucket": "state_changing_or_financial",
        "request_fields": ["questId"],
        "notes": "Downgrades a quest tier.",
    },
}

WRAPPED_STATIC_ONLY_POLICY: dict[str, dict[str, str]] = {
    "GetWalletDataWS": {"bucket": "authenticated_read_only", "notes": "Requires authenticated session guard."},
    "GetSessionsWS": {"bucket": "authenticated_read_only", "notes": "Requires authenticated session; redact IPs."},
    "CheckSeasonRewardWS": {
        "bucket": "side_effect_caution",
        "notes": "Callback receives {operation}; skip live auto-invoke until confirmed read-only.",
    },
    "CheckChampRewardWS": {
        "bucket": "side_effect_caution",
        "notes": "Opens reward dialog; skip live auto-invoke until confirmed read-only.",
    },
    "SignInWS": {"bucket": "auth_mutating_excluded", "notes": "Excluded from read-only verification."},
    "User2faWS": {"bucket": "auth_mutating_excluded", "notes": "Excluded from read-only verification."},
}

HTTP_SDK_COVERAGE: dict[str, dict[str, str]] = {
    "http-home": {
        "sdk_coverage": "covered",
        "sdk_files": "src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/client.py",
        "notes": "Used by refresh_client_version() for index-{build}.js auto-discovery.",
    },
    "http-spa-fallback": {
        "sdk_coverage": "not_needed",
        "sdk_files": "",
        "notes": "Browser SPA HTML shell only.",
    },
    "http-authorize": {
        "sdk_coverage": "covered",
        "sdk_files": "src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/auth/authorization.py",
        "notes": "Core session bootstrap, restore, and ticket refresh.",
    },
    "http-ping-root": {
        "sdk_coverage": "covered",
        "sdk_files": "src/minesweeper_sdk/transport/http.py",
        "notes": "Health check helper GET /ping.",
    },
    "http-ping-subdomain": {
        "sdk_coverage": "covered",
        "sdk_files": "src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/server_selection.py",
        "notes": "Used by ServerSelectionPolicy http_ping probes (6s timeout, body 'OK').",
    },
    "http-socketio-polling": {
        "sdk_coverage": "covered_ws_only",
        "sdk_files": "src/minesweeper_sdk/transport/websocket.py, src/minesweeper_sdk/roles/connection.py",
        "notes": "SDK connects directly over EIO=4 WebSocket transport (no polling fallback).",
    },
    "http-robots": {
        "sdk_coverage": "static_only",
        "sdk_files": "",
        "notes": "Metadata file captured in evidence/LIVE_VERIFIED/robots.txt.",
    },
    "http-sitemap": {
        "sdk_coverage": "static_only",
        "sdk_files": "",
        "notes": "Metadata file captured in evidence/LIVE_VERIFIED/sitemap.xml.",
    },
    "http-manifest": {
        "sdk_coverage": "static_only",
        "sdk_files": "",
        "notes": "PWA manifest archived in assets/en.webmanifest.",
    },
    "http-browserconfig": {
        "sdk_coverage": "static_only",
        "sdk_files": "",
        "notes": "Browser icon config archived in assets/browserconfig.xml.",
    },
    "http-static-bundles": {
        "sdk_coverage": "static_baseline_1064",
        "sdk_files": "src/minesweeper_sdk/profile_metadata_catalog.en-1064.json",
        "notes": "Static assets pinned at build 1064; live homepage serves newer build.",
    },
}


def _check_live_build() -> dict[str, Any]:
    """Perform a read-only comparison of live homepage index-{build}.js vs local build 1064."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; minesweeper-sdk/build-discovery)"}
    home_req = urllib.request.Request("https://minesweeper.online/", headers=headers)
    with urllib.request.urlopen(home_req, timeout=15) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    match = re.search(r"(?:/js/)?index-(\d+)\.js", html, re.IGNORECASE)
    if not match:
        raise RuntimeError("Could not locate index-{build}.js on live homepage")
    live_build = int(match.group(1))
    js_req = urllib.request.Request(f"https://minesweeper.online/js/index-{live_build}.js", headers=headers)
    with urllib.request.urlopen(js_req, timeout=20) as resp:
        js_live = resp.read().decode("utf-8", errors="replace")

    js_base = (ROOT / "assets" / f"index-{BASELINE_BUILD}.js").read_text(encoding="utf-8")

    def extract_ctrls(src: str) -> dict[str, str]:
        pat = re.compile(r'role="([^"]+)";controller="([A-Za-z0-9_]+WS)"')
        out = {m.group(2): m.group(1) for m in pat.finditer(src)}
        for m in re.finditer(r'controller="([A-Za-z0-9_]+WS)"', src):
            out.setdefault(m.group(1), "unknown")
        return out

    def extract_events(src: str) -> set[str]:
        return set(re.findall(r'class extends [A-Za-z0-9_$]+\{name="([A-Za-z0-9_]+Event)"', src))

    c_base = extract_ctrls(js_base)
    c_live = extract_ctrls(js_live)
    e_base = extract_events(js_base)
    e_live = extract_events(js_live)
    return {
        "observed_date": DEFAULT_DISCOVERY_OBSERVATION["observed_date"],
        "baseline_build": BASELINE_BUILD,
        "live_build": live_build,
        "source": f"read-only GET https://minesweeper.online/ and /js/index-{live_build}.js",
        "baseline_controllers": len(c_base),
        "live_controllers": len(c_live),
        "baseline_typed_events": len(e_base),
        "live_typed_events": len(e_live),
        "added_controllers": [
            {"controller": name, "role": c_live[name]} for name in sorted(set(c_live) - set(c_base))
        ],
        "removed_controllers": sorted(set(c_base) - set(c_live)),
        "role_changes": [
            {"controller": k, "from": c_base[k], "to": c_live[k]}
            for k in sorted(set(c_base) & set(c_live))
            if c_base[k] != c_live[k]
        ],
        "added_typed_events": sorted(e_live - e_base),
        "removed_typed_events": sorted(e_base - e_live),
        "policy": DEFAULT_DISCOVERY_OBSERVATION["policy"],
    }


def build_audit(*, live_build: bool = False) -> dict[str, Any]:
    loader = SchemaLoader(ROOT)
    ctrls = loader.load_controllers()
    ev_reg = json.loads((ROOT / "evidence" / "EVIDENCE_REGISTRY.json").read_text(encoding="utf-8"))
    reg_ctrls: dict[str, dict[str, Any]] = ev_reg["controllers"]
    req_schemas: dict[str, Any] = json.loads((ROOT / "protocol" / "REQUEST_SCHEMAS.json").read_text(encoding="utf-8"))
    ev_cat: dict[str, Any] = json.loads((ROOT / "protocol" / "EVENT_CATALOG.json").read_text(encoding="utf-8"))
    http_data: dict[str, Any] = json.loads((ROOT / "protocol" / "http-api" / "endpoints.json").read_text(encoding="utf-8"))

    by_safety: dict[str, dict[str, int]] = {}
    for cls in SafetyClass:
        members = [name for name, m in ctrls.items() if m.safety_class == cls]
        by_safety[cls.value] = {
            "total": len(members),
            "sdk_implemented": sum(1 for n in members if reg_ctrls[n]["sdk_implemented"]),
            "live_verified": sum(1 for n in members if reg_ctrls[n]["runtime_response_verified"]),
            "capture_saved": sum(1 for n in members if reg_ctrls[n]["capture_available"]),
        }

    by_role = dict(sorted(Counter(m.role for m in ctrls.values()).items()))
    by_category = dict(sorted(Counter(m.category for m in ctrls.values()).items()))
    by_comm = dict(sorted(Counter(m.communication_class for m in ctrls.values()).items()))
    by_completeness = dict(sorted(Counter(m.mapping_completeness for m in ctrls.values()).items()))
    partial_breakdown = dict(
        sorted(Counter(m.request_kind for m in ctrls.values() if m.mapping_completeness != "complete").items())
    )

    unwrapped_safe: list[dict[str, Any]] = []
    wrapped_static_only: list[dict[str, Any]] = []
    unknown_safety: list[dict[str, Any]] = []
    for name in sorted(ctrls):
        meta = ctrls[name]
        rc = reg_ctrls[name]
        rs = req_schemas.get(name, {})
        fields = sorted((rs.get("fields") or {}).keys())
        if meta.safety_class in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED) and not rc["sdk_implemented"]:
            plan = UNWRAPPED_SAFE_PLAN.get(name, {"wave": "unassigned", "risk": "review", "notes": ""})
            unwrapped_safe.append(
                {
                    "controller": name,
                    "safety_class": meta.safety_class.value,
                    "role": meta.role,
                    "category": meta.category,
                    "communication_class": meta.communication_class,
                    "mapping_completeness": meta.mapping_completeness,
                    "request_kind": meta.request_kind,
                    "request_fields": fields,
                    "phase2_wave": plan["wave"],
                    "risk": plan["risk"],
                    "notes": plan["notes"],
                }
            )
        if rc["sdk_implemented"] and not rc["runtime_response_verified"]:
            policy = WRAPPED_STATIC_ONLY_POLICY.get(
                name,
                {"bucket": "public_or_guest_eligible", "notes": "Safe read-only candidate for Phase 2 live capture."},
            )
            wrapped_static_only.append(
                {
                    "controller": name,
                    "safety_class": meta.safety_class.value,
                    "role": meta.role,
                    "sdk_files": rc["sdk_files"],
                    "mock_verified": rc["mock_verified"],
                    "verification_bucket": policy["bucket"],
                    "notes": policy["notes"],
                }
            )
        if meta.safety_class == SafetyClass.UNKNOWN:
            u_info = UNKNOWN_SAFETY_AUDIT.get(name, {})
            unknown_safety.append(
                {
                    "controller": name,
                    "role": meta.role,
                    "category": meta.category,
                    "communication_class": meta.communication_class,
                    "request_kind": meta.request_kind,
                    "request_fields": u_info.get("request_fields", fields),
                    "response_fields": u_info.get("response_fields", []),
                    "bucket": u_info.get("bucket", "review"),
                    "reclassification_candidate": u_info.get("reclassification_candidate", "Unknown"),
                    "notes": u_info.get("notes", ""),
                }
            )

    live_verified_without_capture = sorted(
        name
        for name, rc in reg_ctrls.items()
        if rc["runtime_response_verified"] and not rc["capture_available"]
    )

    http_endpoints: list[dict[str, Any]] = []
    for ep in http_data["endpoints"]:
        cov = HTTP_SDK_COVERAGE.get(ep["id"], {"sdk_coverage": "unknown", "sdk_files": "", "notes": ""})
        http_endpoints.append(
            {
                "id": ep["id"],
                "method": ep["method"],
                "path": ep["path"],
                "category": ep["category"],
                "auth_required": ep["auth_required"],
                "sdk_coverage": cov["sdk_coverage"],
                "sdk_files": cov["sdk_files"],
                "notes": cov["notes"],
            }
        )

    typed_events = ev_cat["typed_events"]
    proto_events = ev_cat["protocol_events"]
    cat_names = {e["event_name"] for e in typed_events} | {e["event_name"] for e in proto_events}
    map_names = set(EVENT_DOMAIN_MAP.keys())

    events_audit = {
        "typed_events_total": len(typed_events),
        "typed_events_confirmed": sum(1 for e in typed_events if e["runtime_status"] == "confirmed"),
        "typed_events_unobserved": sum(1 for e in typed_events if e["runtime_status"] != "confirmed"),
        "typed_events_with_payload_schema": sum(1 for e in typed_events if "payload_schema" in e),
        "typed_event_subclasses_in_models": ["AuthorizedEvent", "SessionRevokedEvent", "ContactsEvent"],
        "protocol_events_total": len(proto_events),
        "protocol_events_confirmed": sum(1 for e in proto_events if e["runtime_status"] == "confirmed"),
        "protocol_events_unobserved": sorted(
            e["event_name"] for e in proto_events if e["runtime_status"] != "confirmed"
        ),
        "in_catalog_missing_from_domain_map": sorted(cat_names - map_names),
        "in_domain_map_missing_from_catalog": sorted(map_names - cat_names),
        "synthetic_sdk_events_unregistered": [
            "client_version_changed",
            "server_selection_changed",
            "server_selection_apply_failed",
            "server_selection_failover",
        ],
        "phase3_defects": [
            {
                "id": "EV-1",
                "summary": (
                    "4 synthetic SDK events (client_version_changed, server_selection_changed, "
                    "server_selection_apply_failed, server_selection_failover) are missing from "
                    "EventRegistry and get dispatched as UnknownPushEvent(domain='unknown')."
                ),
            },
            {
                "id": "EV-2",
                "summary": (
                    "EVENT_DOMAIN_MAP contains typo 'LoadMoreEvent' (catalog name is 'ChatLoadMoreEvent') "
                    "and omits server_selection_* events."
                ),
            },
            {
                "id": "EV-3",
                "summary": (
                    "RoleConnection._handle_packet() does not dispatch 'connect_error' or 'disconnect' "
                    "to EventDispatcher."
                ),
            },
        ],
    }

    sdk_edge_cases = [
        {
            "file": "src/minesweeper_sdk/domains/marketplace.py",
            "issue": "str(p.get('itemType', item_type)) and str(p.get('coinClass', coin_class)) coerce JSON null to 'None'.",
            "target_phase": "Phase 2",
        },
        {
            "file": "src/minesweeper_sdk/auth/session.py",
            "issue": "Numeric isinstance(..., (int, float)) checks do not exclude bool.",
            "target_phase": "Phase 2",
        },
        {
            "file": "src/minesweeper_sdk/auth/post_2fa.py",
            "issue": "isinstance(..., int) checks do not exclude bool.",
            "target_phase": "Phase 2",
        },
        {
            "file": "src/minesweeper_sdk/domains/account.py",
            "issue": "session_id isinstance(sid, (int, float)) check does not exclude bool.",
            "target_phase": "Phase 2",
        },
        {
            "file": "src/minesweeper_sdk/domains/leaderboards.py",
            "issue": "count and maintenance_time isinstance(..., (int, float)) checks do not exclude bool.",
            "target_phase": "Phase 2",
        },
        {
            "file": "src/minesweeper_sdk/server_selection.py",
            "issue": "lat/lon/distanceFactor/cnDistanceFactor isinstance(..., (int, float)) checks do not exclude bool.",
            "target_phase": "Phase 2",
        },
    ]

    build_drift = _check_live_build() if live_build else DEFAULT_DISCOVERY_OBSERVATION

    return {
        "milestone": "M31",
        "baseline_build": BASELINE_BUILD,
        "summary": {
            "total_controllers": len(ctrls),
            "sdk_implemented": ev_reg["summary"]["sdk_implemented"],
            "runtime_response_verified": ev_reg["summary"]["runtime_response_verified"],
            "capture_available": ev_reg["summary"]["capture_available"],
            "live_verified_without_capture": len(live_verified_without_capture),
            "mock_verified": ev_reg["summary"]["mock_verified"],
            "coverage_classifications": ev_reg["summary"]["coverage_classifications"],
            "http_endpoints_count": len(http_endpoints),
            "unwrapped_safe_count": len(unwrapped_safe),
            "wrapped_static_only_count": len(wrapped_static_only),
            "unknown_safety_count": len(unknown_safety),
            "partial_controllers_count": by_completeness.get("partial", 0),
        },
        "breakdowns": {
            "by_safety_class": by_safety,
            "by_role": by_role,
            "by_category": by_category,
            "by_communication_class": by_comm,
            "by_mapping_completeness": by_completeness,
            "partial_request_kind_breakdown": partial_breakdown,
        },
        "http_endpoints": http_endpoints,
        "unwrapped_safe": unwrapped_safe,
        "wrapped_static_only": wrapped_static_only,
        "live_verified_without_capture": live_verified_without_capture,
        "unknown_safety": unknown_safety,
        "events_audit": events_audit,
        "build_drift": build_drift,
        "sdk_edge_cases": sdk_edge_cases,
    }


def render_handoff_md(audit: dict[str, Any]) -> str:
    s = audit["summary"]
    b = audit["breakdowns"]
    ev = audit["events_audit"]
    bd = audit["build_drift"]

    lines: list[str] = [
        "# Handoff - Full API Inventory, Registry Sync & Audit Baseline (M31)",
        "",
        "## Scope & Baseline",
        "",
        "- **Milestone**: M31 (Phase 1 of 4: Inventory -> Read-Only + Runtime Evidence -> Events & Protocol -> Write API Review)",
        f"- **Canonical protocol baseline**: build `{audit['baseline_build']}` (`{s['total_controllers']}` WS controllers, `{s['http_endpoints_count']}` HTTP endpoints, `{ev['typed_events_total']}` typed events, `{ev['protocol_events_total']}` protocol events)",
        "- **Branch**: `feat/m31-api-inventory-and-audit` (branched from `chore/sdk-codebase-cleanup` @ `497c775`; PR `#1` and `msw-market-agent` pin untouched)",
        "- **Source artifacts**: [EVIDENCE_REGISTRY.json](../../evidence/EVIDENCE_REGISTRY.json), [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md), [API_INVENTORY_AUDIT.json](../../discovery/API_INVENTORY_AUDIT.json)",
        "- **Generator**: [audit_api_inventory.py](../../scripts/audit_api_inventory.py) and [build_evidence_registry.py](../../scripts/build_evidence_registry.py)",
        "",
        "## 1. Registry Sync Fix",
        "",
        "Updated `_find_sdk_controllers()` in [build_evidence_registry.py](../../scripts/build_evidence_registry.py) to scan only real RPC wrapper modules (`src/minesweeper_sdk/client.py`, `src/minesweeper_sdk/domains/*.py`, `src/minesweeper_sdk/auth/*.py`) with both single- and double-quote matching. Added `pipeline_files` via `_find_pipeline_referenced_controllers()` for passive references in `evidence_pipeline/` and `profile_integration.py`.",
        "",
        "- Resolved 3 drifted M19 controllers (`FetchUserWorthTableWS`, `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`): now correctly marked `sdk_implemented=true` and `IMPLEMENTED` in [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md).",
        f"- Reconciled summary counts: `sdk_implemented={s['sdk_implemented']}`, `LIVE_VERIFIED={s['coverage_classifications']['LIVE_VERIFIED']}` (`capture_available={s['capture_available']}`), `IMPLEMENTED={s['coverage_classifications']['IMPLEMENTED']}`, `SCHEMA_KNOWN={s['coverage_classifications']['SCHEMA_KNOWN']}`, `BLOCKED={s['coverage_classifications']['BLOCKED']}`, `UNSUPPORTED={s['coverage_classifications']['UNSUPPORTED']}`, `mock_verified={s['mock_verified']}`.",
        "",
        "## 2. Controller Breakdown (250 Total, Build 1064)",
        "",
        "| SafetyClass | Total | SDK Implemented | Live Verified | Capture Saved |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for cls_name, stats in b["by_safety_class"].items():
        lines.append(
            f"| `{cls_name}` | {stats['total']} | {stats['sdk_implemented']} | "
            f"{stats['live_verified']} | {stats['capture_saved']} |"
        )
    lines.extend(
        [
            "",
            f"- **By role**: {', '.join(f'`{k}`={v}' for k, v in b['by_role'].items())}",
            f"- **By communication class**: {', '.join(f'`{k}`={v}' for k, v in b['by_communication_class'].items())}",
            f"- **By mapping completeness**: {', '.join(f'`{k}`={v}' for k, v in b['by_mapping_completeness'].items())} (partial: {', '.join(f'`{k}`={v}' for k, v in b['partial_request_kind_breakdown'].items())})",
            f"- **By category**: {', '.join(f'`{k}`={v}' for k, v in b['by_category'].items())}",
            "",
            "## 3. HTTP Endpoints Inventory (11 Endpoints)",
            "",
            "| ID | Method | Path | Auth | SDK Coverage | SDK Files |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for ep in audit["http_endpoints"]:
        files = ep["sdk_files"] or "-"
        lines.append(
            f"| `{ep['id']}` | `{ep['method']}` | `{ep['path']}` | `{ep['auth_required']}` | `{ep['sdk_coverage']}` | {files} |"
        )

    lines.extend(
        [
            "",
            "## 4. Unwrapped Safe Controllers (26 Total: 19 PublicReadOnly, 7 SessionScoped)",
            "",
            "| Controller | Safety | Role | Comm | Completeness | Request Fields | Wave | Risk | Notes |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for item in audit["unwrapped_safe"]:
        f_str = ", ".join(item["request_fields"]) if item["request_fields"] else "-"
        lines.append(
            f"| `{item['controller']}` | `{item['safety_class']}` | `{item['role']}` | "
            f"`{item['communication_class']}` | `{item['mapping_completeness']}` | `{f_str}` | "
            f"`{item['phase2_wave']}` | `{item['risk']}` | {item['notes']} |"
        )

    lines.extend(
        [
            "",
            "### Side-Effect Caution List (Do Not Blindly Auto-Invoke in Phase 2)",
            "",
            "- `CheckArenaFinishedWS`: called alongside `FinishArenaWS` when `gameNumber >= r.games` in `assets/index-1064.js`.",
            "- `CheckSeasonRewardWS`, `CheckPvpSeasonRewardWS`, `CheckChampRewardWS`, `CheckEventCompensationWS`: callbacks receive `{operation}` / `{reward}` / `{comp}` and open reward dialogs.",
            "- `GetTradeDetailDataWS(visit=True)`: sends `tradeDetailVisit=True`.",
            "- `GetNftWS(isUpdate=True)`: sends `isUpdate=True` (default wrapper to `False`).",
            "",
            "## 5. Wrapped `static-only` Controllers (28 Total) & Capture Gaps",
            "",
            f"- **{s['live_verified_without_capture']}/{s['runtime_response_verified']}** `LIVE_VERIFIED` controllers currently lack saved redacted captures in `evidence/LIVE_VERIFIED/`.",
            f"- **{s['wrapped_static_only_count']}** SDK-wrapped controllers remain `static-only`:",
            "",
            "| Controller | Safety | Role | Verification Bucket | Notes |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for item in audit["wrapped_static_only"]:
        lines.append(
            f"| `{item['controller']}` | `{item['safety_class']}` | `{item['role']}` | "
            f"`{item['verification_bucket']}` | {item['notes']} |"
        )

    lines.extend(
        [
            "",
            "## 6. Audit of 16 `Unknown` Safety Controllers",
            "",
            "Static inspection of `assets/index-1064.js` shows 4 read/bootstrap/sync candidates and 12 state-changing/financial controllers (classified `Unknown` solely due to prefix heuristics in [loader.py](../../src/minesweeper_sdk/schemas/loader.py)):",
            "",
            "| Controller | Role | Bucket | Reclassification Candidate | Fields | Notes |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for item in audit["unknown_safety"]:
        f_str = ", ".join(item["request_fields"]) if item["request_fields"] else "-"
        lines.append(
            f"| `{item['controller']}` | `{item['role']}` | `{item['bucket']}` | "
            f"`{item['reclassification_candidate']}` | `{f_str}` | {item['notes']} |"
        )

    lines.extend(
        [
            "",
            "## 7. Events & Protocol Audit (Phase 3 Inputs)",
            "",
            f"- **Typed events**: `{ev['typed_events_total']}` total (`{ev['typed_events_confirmed']}` confirmed: `ApiEvent`, `ContactsEvent`; `{ev['typed_events_unobserved']}` unobserved; `{ev['typed_events_with_payload_schema']}` with payload schemas in [EVENT_CATALOG.json](../../protocol/EVENT_CATALOG.json)).",
            f"- **Typed subclasses in `events/models.py`**: {', '.join(f'`{x}`' for x in ev['typed_event_subclasses_in_models'])}.",
            f"- **Protocol events**: `{ev['protocol_events_total']}` total (`{ev['protocol_events_confirmed']}` confirmed; unobserved: {', '.join(f'`{x}`' for x in ev['protocol_events_unobserved'])}).",
            f"- **Domain map drift**: missing from catalog: {', '.join(f'`{x}`' for x in ev['in_domain_map_missing_from_catalog'])}; missing from map: {ev['in_catalog_missing_from_domain_map'] or 'none'}.",
            "- **Confirmed Phase 3 defects**:",
        ]
    )
    for defect in ev["phase3_defects"]:
        lines.append(f"  - **{defect['id']}**: {defect['summary']}")

    lines.extend(
        [
            "- **SchemaValidator limits**: `expression` payloads are unchecked; missing required keys on `object` requests are not enforced; `14` `Fetch*TableWS` + `10` expression-arg controllers remain `partial`.",
            "",
            "## 8. Live Production Build Drift (Build 1089 vs Baseline 1064)",
            "",
            f"- Observed `{bd['observed_date']}` via `{bd['source']}`.",
            f"- Controllers: `{bd['baseline_controllers']}` -> `{bd['live_controllers']}` (`+{len(bd['added_controllers'])}` added, `{len(bd['removed_controllers'])}` removed, `{len(bd['role_changes'])}` role changes).",
            f"- Typed events: `{bd['baseline_typed_events']}` -> `{bd['live_typed_events']}` (`+{len(bd['added_typed_events'])}` added, `{len(bd['removed_typed_events'])}` removed).",
            "- Added controllers in build `1089`:",
        ]
    )
    for ac in bd["added_controllers"]:
        notes = ac.get("notes", "")
        cand = ac.get("candidate_safety", "review")
        lines.append(f"  - `{ac['controller']}` (`role={ac['role']}`, candidate `{cand}`): {notes}")
    lines.append(f"- **Policy**: {bd['policy']}")

    lines.extend(
        [
            "",
            "## 9. Minor Core SDK Edge Cases Logged for Phase 2",
            "",
        ]
    )
    for ec in audit["sdk_edge_cases"]:
        lines.append(f"- `{ec['file']}` ({ec['target_phase']}): {ec['issue']}")

    lines.extend(
        [
            "",
            "## Next Milestone",
            "",
            "- **Phase 2 (M32)**: Expand read-only wrappers (Waves 2A/2B/2C, excluding side-effect caution endpoints), fix logged `None`/`bool` edge cases, widen `evidence_pipeline/` beyond profile endpoints, and run opt-in read-only live verification with redacted captures.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate M31 full API inventory audit deliverables.")
    parser.add_argument(
        "--check-live-build",
        action="store_true",
        help="Perform read-only homepage and bundle fetch to refresh live build drift.",
    )
    args = parser.parse_args()

    audit = build_audit(live_build=args.check_live_build)
    json_path = ROOT / "discovery" / "API_INVENTORY_AUDIT.json"
    json_path.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    md_path = ROOT / "docs" / "dev" / "HANDOFF_M31_API_INVENTORY_AUDIT.md"
    md_path.write_text(render_handoff_md(audit), encoding="utf-8")

    print(
        f"Generated {json_path.relative_to(ROOT)} and {md_path.relative_to(ROOT)}: "
        + json.dumps(audit["summary"])
    )


if __name__ == "__main__":
    main()
