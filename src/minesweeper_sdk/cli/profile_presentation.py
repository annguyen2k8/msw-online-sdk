"""Player-oriented profile view models for CLI presentation.

Builds semantic presentation models from existing CLI command data and existing
metadata resolvers. No network calls, no fabricated values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from .context import json_ready
from .terminal import ARENA_COIN_ID_COLOR_KEYS, GEM_ID_COLOR_KEYS, PARTS_ID_COLOR_KEYS

SLOT_LABELS = {"0": "Engine", "1": "Hull", "2": "Torpedoes", "3": "Radar", "4": "Sonar"}
MODE_LABELS = {
    "wins1": "Beginner",
    "wins2": "Intermediate",
    "wins3": "Expert",
    "wins4": "Custom",
    "wins11": "Easy NG",
    "wins12": "Medium NG",
    "wins13": "Hard NG",
    "wins14": "Evil NG",
    "wins15": "Custom NG",
    "wins50": "PvP",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, (int, float, bool)):
        return str(value)
    return None


def _format_number(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            value = int(value)
        else:
            return f"{value:,.3f}".rstrip("0").rstrip(".")
    return f"{int(value):,}"


def format_duration_ms(value: Any) -> str | None:
    """Format milliseconds into a compact readable duration."""
    if not _is_number(value):
        return None
    ms_total = int(value)
    if ms_total < 0:
        return None
    seconds, ms = divmod(ms_total, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    days, hour = divmod(hours, 24)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hour or (days and (minute or sec or ms)):
        parts.append(f"{hour}h")
    if minute or ((days or hour) and (sec or ms)):
        parts.append(f"{minute}m")
    # Keep sub-minute precision when meaningful.
    if ms and not days and not hour:
        sec_text = f"{sec}.{ms:03d}".rstrip("0").rstrip(".")
        parts.append(f"{sec_text}s")
    elif sec or not parts:
        parts.append(f"{sec}s")
    return " ".join(parts)


def _pct(numerator: Any, denominator: Any) -> str | None:
    if not _is_number(numerator) or not _is_number(denominator):
        return None
    den = float(denominator)
    if den <= 0:
        return None
    return f"{(float(numerator) / den) * 100:.1f}%"



# Verified build-1064 PvP league names (assets/en-1064.js / index-1064.js pvp_league_{tier})
_PVP_LEAGUE_NAMES = {
    0: "Iron",
    1: "Bronze",
    2: "Silver",
    3: "Gold",
    4: "Platinum",
    5: "Master",
    6: "Grandmaster",
}

# Verified build-1064 rank thresholds (assets/index-1064.js: R21 + g298, en-1064.js rank_* labels).
# g298(score): highest threshold <= score.
_RANK_THRESHOLDS: list[tuple[int, str]] = [
    (1, "Rookie"),
    (100, "Private"),
    (200, "Sergeant"),
    (300, "Lieutenant"),
    (400, "Captain"),
    (500, "Major"),
    (600, "Colonel"),
    (700, "Brigadier General"),
    (800, "Major General"),
    (900, "Lieutenant General"),
    (1000, "General of the Army"),
    (1100, "Field Marshal"),
    (1200, "Supreme Marshal"),
]


def _derive_rank_name(score: Any) -> str | None:
    if not _is_number(score):
        return None
    s = int(score)
    if s <= 0:
        return "Rookie" if s == 0 else None
    name: str | None = None
    for threshold, rank_name in _RANK_THRESHOLDS:
        if s >= threshold:
            name = rank_name
    return name


def _derive_pvp_league(mmr: Any) -> tuple[str | None, int | None]:
    """Derive PvP league name/rating from mmr (build-1064 verified).

    Evidence (assets/index-1064.js):
      m71(t): !t||t<=850 ? 0 : t<1100 ? floor((t-850)/5) : floor((t-1000)/2)
      UI: show league when mmr > 3; else show "no league" progress.
          i("pvp_league_"+floor(m71(mmr)/100)) + " (" + m71(mmr) + ")"
    """
    if not _is_number(mmr):
        return None, None
    t = int(mmr)
    if t <= 3:
        return None, None
    if t <= 850:
        rating = 0
    elif t < 1100:
        rating = (t - 850) // 5
    else:
        rating = (t - 1000) // 2
    tier = max(0, min(6, rating // 100))
    return _PVP_LEAGUE_NAMES.get(tier), rating

def format_endurance_points(points: Any, *, short: bool = True) -> str | None:
    """Format endurance score as remaining-time duration.

    Verified from local build-1064 bundle (assets/index-1064.js, g230):
      a = 864e5 - t; renders hours/minutes (and seconds when not short mode).
    Also matches observed sample: endBestPoints=75,333,000 => 3h 4m 27s remaining.
    Raw points must be preserved separately.
    """
    if not _is_number(points):
        return None
    pts = int(points)
    # g230 domain: t is endurance value within a 24h window (86400000ms).
    # 0/negative/no-result sentinels are not shown as a "best time".
    if pts <= 0 or pts >= 86_400_000:
        return None
    remaining_ms = 86_400_000 - pts
    total_seconds = round(remaining_ms / 1000)
    hours, rem = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    if short:
        if hours > 0:
            return f"{hours}h {minutes}m"
        if minutes > 0:
            return f"{minutes}m {seconds}s"
        return f"{seconds}s"
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def profile_unknown_name(kind: str, raw_id: Any) -> str:
    # Preserve explicit unknown label contract.
    return f"Unknown {kind} (ID: {raw_id})"


def _get_level_result_map(profile: dict[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        val = profile.get(key)
        if isinstance(val, dict) and val:
            return val
    return {}


def _level_value(result_map: dict[Any, Any], level: str, field: str) -> Any:
    node = result_map.get(level)
    if isinstance(node, dict):
        return node.get(field)
    node = result_map.get(int(level)) if level.isdigit() else None
    if isinstance(node, dict):
        return node.get(field)
    return None


def _format_best_time_seconds(ms_value: Any) -> str | None:
    """Format best-time duration (ms) as seconds.

    The profile UI shows whole-second best times (reference: 4710ms->4, 43855ms->43,
    130478ms->130). We truncate to whole seconds for compact parity; detailed mode can
    still expose precise durations elsewhere when needed.
    """
    if not _is_number(ms_value):
        return None
    total_ms = int(ms_value)
    if total_ms < 0:
        return None
    # Truncate to whole seconds (matches observed profile UI display).
    return str(total_ms // 1000)


def _format_eff_percent(eff100_value: Any) -> str | None:
    """Format eff100 (percent*100) as a percent string.

    Observed payload uses integer eff100 (e.g. 13333 => 133.33%). The game profile UI
    displays whole-percent values (reference: 133% / 116% / 103%). Round to nearest
    whole percent for compact parity; raw eff100 remains available in JSON/profile payload.
    """
    if not _is_number(eff100_value):
        return None
    pct = round(float(eff100_value) / 100.0)
    return f"{pct}%"


def _joined_triple(values: list[str | None]) -> str | None:
    if not values or any(v is None for v in values):
        return None
    return " / ".join(v for v in values if v is not None)


def _load_profile_metadata_catalog_safe() -> Any:
    try:
        from ..profile_metadata import load_latest_profile_metadata_catalog

        return load_latest_profile_metadata_catalog()
    except Exception:
        pass
    try:
        from ..profile_metadata import load_profile_metadata_catalog

        return load_profile_metadata_catalog()
    except Exception:
        return None


def _normalize_eq_payload(item: Any) -> dict[str, Any] | None:
    if item is None:
        return None
    if isinstance(item, dict):
        return dict(item)
    if hasattr(item, "to_dict") and callable(item.to_dict):
        try:
            out = item.to_dict()
            return out if isinstance(out, dict) else {"value": out}
        except Exception:
            return {"value": str(item)}
    # Raw ID / scalar reference (common in profile.user_stat.eq and inventory.eq).
    if isinstance(item, (str, int, float, bool)):
        return {"item_id": item}
    return {"value": item}


def _pick(d: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in d and d[key] is not None:
            return d[key]
    # case-insensitive fallback
    lower = {str(k).lower(): k for k in d}
    for key in keys:
        real = lower.get(key.lower())
        if real is not None and d.get(real) is not None:
            return d.get(real)
    return None


def _rarity_from_code(model_code: str | None) -> str | None:
    if not model_code:
        return None
    code = model_code.strip().upper()
    if len(code) < 2:
        return None
    # Expected forms like RE-..., P H-..., CE...
    prefix = code[0]
    kind = code[1]
    if kind not in {"E", "H", "T", "R", "S"}:
        return None
    from .terminal import RARITY_BY_PREFIX

    return RARITY_BY_PREFIX.get(prefix)


def resolve_item_display(raw_id: Any, *, catalog: Any = None, context: str = "item") -> dict[str, Any]:
    """Resolve a name for human display without fabricating."""
    rid = "" if raw_id is None else str(raw_id)
    if catalog is None:
        catalog = _load_profile_metadata_catalog_safe()
    if catalog is None:
        return {
            "name": profile_unknown_name(context, rid),
            "id": rid,
            "kind": context,
            "resolved": False,
            "status": "catalog_unavailable",
            "details": "",
            "attributes": [],
            "rarity": None,
            "model_code": None,
            "equipment_type": None,
        }
    try:
        from ..equipment_codec import (
            is_probably_encoded_equipment_item_type,
            resolve_equipment_item_type,
        )
        from ..profile_metadata import (
            MetadataResolutionStatus,
            classify_inventory_item_id,
            resolve_inventory_metadata,
        )

        cls = classify_inventory_item_id(rid)
        category = str(cls.get("category") or "unknown")
        if category == "encoded_equipment_item_type_candidate" or is_probably_encoded_equipment_item_type(rid):
            eq = resolve_equipment_item_type(rid, catalog=catalog)
            if eq.decoded.is_encoded_equipment:
                name = eq.rarity_type_name
                rarity_name = (eq.rarity_name or "").strip().lower() or None
                type_name = eq.type_name
                if not name:
                    type_part = type_name or profile_unknown_name("equipment type", eq.decoded.type_id)
                    rarity_part = eq.rarity_name or profile_unknown_name("rarity", eq.decoded.rarity_id)
                    name = f"{rarity_part} {type_part}".strip()
                attrs: list[str] = []
                if eq.decoded.quality is not None:
                    attrs.append(f"quality {eq.decoded.quality}")
                if eq.decoded.upgrade is not None:
                    attrs.append(f"upgrade {eq.decoded.upgrade}")
                if eq.decoded.perfect_level:
                    attrs.append(f"perfect {eq.decoded.perfect_level}")
                # Decoded prop values exist but stat names/units are not evidenced in local assets.
                # Keep as internal/evidence note only; do not present as named modifiers.
                if eq.gem_name:
                    attrs.append(f"gem: {eq.gem_name}")
                elif eq.decoded.gem_id is not None:
                    attrs.append(f"gem: {profile_unknown_name('gem', eq.decoded.gem_id)}")
                return {
                    "name": name,
                    "id": rid,
                    "kind": "equipment",
                    "resolved": bool(eq.rarity_type_name),
                    "status": "resolved" if eq.rarity_type_name else "partially_resolved",
                    "details": ", ".join(attrs),
                    "attributes": attrs,
                    "rarity": rarity_name,
                    "model_code": None,  # no evidence-backed model code from decoded itemType alone
                    "equipment_type": type_name,
                    "decoded": json_ready(eq.decoded.to_dict()),
                    "provenance": {
                        "catalog_build": eq.catalog_build,
                        "catalog_locale": eq.catalog_locale,
                        "evidence_level": eq.decoded.evidence_level,
                    },
                }

        meta = resolve_inventory_metadata(rid, catalog=catalog)
        if meta.display_name and meta.resolution_status == MetadataResolutionStatus.RESOLVED:
            kind = meta.category or context
            color_key = None
            if kind == "gem":
                color_key = GEM_ID_COLOR_KEYS.get(rid)
            elif kind == "gem_variant":
                color_key = GEM_ID_COLOR_KEYS.get("9")
            elif kind in ("arena_coin", "arena_coin_short"):
                color_key = ARENA_COIN_ID_COLOR_KEYS.get(rid)
            elif kind == "equipment_part":
                color_key = PARTS_ID_COLOR_KEYS.get(rid)
            return {
                "name": meta.display_name,
                "id": rid,
                "kind": kind,
                "resolved": True,
                "status": meta.resolution_status.value,
                "details": "",
                "attributes": [],
                "rarity": None,
                "model_code": None,
                "equipment_type": None,
                "color_key": color_key,
                "provenance": {"catalog_build": meta.build, "catalog_locale": meta.locale, "evidence_level": meta.evidence_level},
            }
        kind = meta.category if meta.category and meta.category != "unknown" else context
        color_key = None
        if kind == "gem":
            color_key = GEM_ID_COLOR_KEYS.get(rid)
        elif kind == "gem_variant":
            color_key = GEM_ID_COLOR_KEYS.get("9")
        elif kind in ("arena_coin", "arena_coin_short"):
            color_key = ARENA_COIN_ID_COLOR_KEYS.get(rid)
        elif kind == "equipment_part":
            color_key = PARTS_ID_COLOR_KEYS.get(rid)
        return {
            "name": profile_unknown_name(kind, rid),
            "id": rid,
            "kind": kind,
            "resolved": False,
            "status": meta.resolution_status.value if hasattr(meta.resolution_status, "value") else str(meta.resolution_status),
            "details": "",
            "attributes": [],
            "rarity": None,
            "model_code": None,
            "equipment_type": None,
            "color_key": color_key,
            "provenance": {"catalog_build": meta.build, "catalog_locale": meta.locale, "evidence_level": meta.evidence_level},
        }
    except Exception:
        return {
            "name": profile_unknown_name(context, rid),
            "id": rid,
            "kind": context,
            "resolved": False,
            "status": "resolution_error",
            "details": "",
            "attributes": [],
            "rarity": None,
            "model_code": None,
            "equipment_type": None,
        }


def _equipment_card_from_item(item: Any, *, catalog: Any = None, slot: str | None = None, boosts: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = _normalize_eq_payload(item)
    if payload is None:
        return {"slot": slot, "name": "(empty)", "empty": True, "resolved": True, "rarity": None, "model_code": None}

    item_ref = _pick(payload, "itemType", "item_type", "itemId", "item_id", "id")
    display = resolve_item_display(item_ref, catalog=catalog, context="equipment") if item_ref is not None else {
        "name": "Unknown equipment (missing item reference)",
        "id": None,
        "kind": "equipment",
        "resolved": False,
        "status": "missing_item_reference",
        "details": "",
        "attributes": [],
        "rarity": None,
        "model_code": None,
        "equipment_type": None,
    }

    model_code = _clean_text(_pick(payload, "code", "modelCode", "model_code", "itemCode", "item_code"))
    rarity = _rarity_from_code(model_code) or display.get("rarity")
    eq_type = display.get("equipment_type")
    if not eq_type and model_code and len(model_code) >= 2:
        from .terminal import EQUIPMENT_TYPE_BY_PREFIX

        eq_type = EQUIPMENT_TYPE_BY_PREFIX.get(model_code[1].upper())

    # Evidence-backed fallback: model-code prefixes encode rarity/type (terminal.py maps, used by CLI).
    # Only when resolver could not produce a name.
    if isinstance(display, dict) and not display.get("resolved"):
        if isinstance(rarity, str) and isinstance(eq_type, str):
            display = {**display, "name": f"{rarity.capitalize()} {eq_type}", "resolved": False, "status": "derived_from_model_code_prefix"}
        elif isinstance(eq_type, str):
            display = {**display, "name": eq_type, "resolved": False, "status": "derived_from_model_code_prefix"}

    # Keep only evidence-backed fields.
    upgrade_level = _pick(payload, "upgradeLevel", "upgrade_level", "level", "upgrade")
    max_upgrade = _pick(payload, "maxUpgradeLevel", "max_upgrade_level", "maxLevel", "max_level")
    quality = _pick(payload, "quality")
    boosted = _pick(payload, "boosted", "boostedUntil", "boosted_until", "boostDuration", "boost_duration")
    est_price = _pick(payload, "estimatedPrice", "estimated_price", "estPrice", "price")

    # Boosted status can be derived from profile.user_stat.boosts[itemId] timestamp (ms).
    # Evidence: index-1064.js compares boosts[itemType] > Date.now(). We do not guess active/expired
    # without a timestamp; when only timestamp exists we display it as a timestamp value.
    if boosted is None and isinstance(boosts, dict) and item_ref is not None:
        boosts_any: dict[Any, Any] = boosts
        bval = boosts_any.get(str(item_ref))
        if bval is None and isinstance(item_ref, int):
            bval = boosts_any.get(item_ref)
        if bval is not None:
            boosted = bval

    decoded = display.get("decoded") if isinstance(display, dict) else None
    if isinstance(decoded, dict):
        if upgrade_level is None and decoded.get("upgrade") is not None:
            # Verified build-1064 decode (i152/g286): upgrade level is encoded in item id.
            upgrade_level = decoded.get("upgrade")
        if quality is None and decoded.get("quality") is not None:
            # Verified build-1064 decode (i152): quality is derived from encoded props/upgrade.
            quality = decoded.get("quality")
        # Enrich decoded gem with catalog name for display (no guessing; catalog-backed).
        if decoded.get("gem_id") is not None and not decoded.get("gem_name"):
            gem_entry = resolve_item_display(decoded.get("gem_id"), catalog=catalog, context="item")
            if isinstance(gem_entry, dict) and gem_entry.get("resolved"):
                decoded = {**decoded, "gem_name": gem_entry.get("name")}

    # Max upgrade level: verified build-1064 g289(gem) => gem>=10 ? 10 : 5.
    # Only used when payload lacks explicit max and decoded gem id is known.
    if max_upgrade is None:
        gem_id = decoded.get("gem_id") if isinstance(decoded, dict) else None
        if isinstance(gem_id, int):
            max_upgrade = 10 if gem_id >= 10 else 5

    modifiers = _pick(payload, "modifiers", "bonuses", "stats", "effects")
    if isinstance(modifiers, dict):
        modifier_lines = [f"{k}: {_format_number(v) if _is_number(v) else v}" for k, v in modifiers.items()]
    elif isinstance(modifiers, list):
        modifier_lines = [str(v) for v in modifiers if v is not None]
    else:
        modifier_lines = []

    # If no explicit structured modifiers but decoded prop values exist, show unresolved values only.
    if not modifier_lines:
        for attr in display.get("attributes") or []:
            if "bonus values" in str(attr):
                modifier_lines.append(str(attr))

    # Optional explicit stat labels are only used when payload provides labeled modifier objects.
    # Decoded equipment prop indices (0..4) are intentionally NOT named here: no local evidence
    # maps prop index -> stat name/slot percent (would be guessing).
    # (keep `decoded` as enriched above; do not overwrite)
    card = {
        "slot": slot,
        "name": display.get("name"),
        "id": display.get("id"),
        "rarity": rarity,
        "rarity_label": rarity.capitalize() if isinstance(rarity, str) else None,
        "model_code": model_code,
        "equipment_type": eq_type,
        "resolved": bool(display.get("resolved")),
        "status": display.get("status"),
        "details": display.get("details") or "",
        "modifiers": modifier_lines,
        "upgrade_level": upgrade_level,
        "max_upgrade_level": max_upgrade,
        "quality": quality,
        "boosted": boosted,
        "estimated_price": est_price,
        "empty": False,
        "raw_ref_present": item_ref is not None,
        "notes": [],
        "decoded": decoded,
        "evidence": {
            "model_code_source": "payload" if model_code else "unavailable",
            "modifiers_source": "payload" if modifier_lines and isinstance(modifiers, (dict, list)) else "unavailable",
            "quality_source": "payload_or_decoded_display" if quality is not None else "unavailable",
            "max_upgrade_source": "payload" if _pick(payload, "maxUpgradeLevel", "max_upgrade_level", "maxLevel", "max_level") is not None else ("derived_from_gem_g289" if max_upgrade is not None else "unavailable"),
        },
    }
    if item_ref is not None and not model_code:
        card["notes"].append("model code unavailable")
    if not modifier_lines:
        card["notes"].append("modifiers unavailable")
    return card


@dataclass
class ProfileViewSection:
    title: str
    lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"title": self.title, "lines": list(self.lines)}


def _add_section(sections: list[ProfileViewSection], title: str, lines: list[str]) -> None:
    filtered = [line for line in lines if line and str(line).strip()]
    if filtered:
        sections.append(ProfileViewSection(title=title, lines=filtered))


def _pick_stat(stats: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in stats and stats[key] is not None:
            return stats[key]
    return None


# Verified season-id -> display-code mappings.
# ONLY add explicit entries backed by authoritative evidence. Do not guess.
VERIFIED_SEASON_CODE_BY_ID: dict[str, str] = {}

# Verified static formula from build-1064 bundle (assets/index-1064.js, g254):
#   static g254(t){return"S"+(t-24192+1)}
# Evidence: local bundled JS asset (build 1064). Observed sample: 24323 -> S132.
_SEASON_CODE_BASE_ID = 24192


def resolve_season_code(season_id: Any, *, mapping: dict[str, str] | None = None) -> str | None:
    """Resolve a season numeric/string ID to a display code (e.g. "S132").

    - mapping=None (default): use explicit verified overrides, then build-1064 g254 formula.
    - mapping provided: use only that explicit mapping (no formula fallback).

    Formula evidence (local build-1064, assets/index-1064.js g254):
      return "S" + (t - 24192 + 1)
    """
    if season_id is None:
        return None
    key = str(season_id).strip()
    if not key:
        return None
    if mapping is not None:
        code = mapping.get(key)
        return code.strip() if isinstance(code, str) and code.strip() else None
    code = VERIFIED_SEASON_CODE_BY_ID.get(key)
    if isinstance(code, str) and code.strip():
        return code.strip()
    # Verified build-1064 formula (g254): S + (season_id - 24192 + 1)
    if isinstance(season_id, bool):
        return None
    try:
        sid = int(key)
    except (TypeError, ValueError):
        return None
    if sid < _SEASON_CODE_BASE_ID:
        return None
    return f"S{sid - _SEASON_CODE_BASE_ID + 1}"


def _resolve_season_display(profile: dict[str, Any], us: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    """Resolve season label and values from verified payload fields.

    Evidence (local):
    - PlayerProfile.season_user_stat / user_stat may carry `season` (numeric ID in observed payloads).
    - Season-level score and eventItems are present in season_user_stat.
    - Season code is resolved via build-1064 g254 formula (assets/index-1064.js):
      "S" + (season_id - 24192 + 1). Example: 24323 -> S132.
    """
    season_stat = profile.get("season_user_stat") if isinstance(profile.get("season_user_stat"), dict) else {}
    season_id = _pick_stat(season_stat, "season") if season_stat else None
    if season_id is None:
        season_id = _pick_stat(us, "season", "currentSeason")

    season_score = _pick_stat(season_stat, "score") if season_stat else None
    season_event_items = _pick_stat(season_stat, "eventItems") if season_stat else None
    season_wins = _pick_stat(season_stat, "winsAll") if season_stat else None
    season_code = resolve_season_code(season_id)
    meta = {
        "season_id": season_id,
        "season_score": season_score,
        "season_event_items": season_event_items,
        "season_wins": season_wins,
        "season_source": "season_user_stat" if season_stat else "user_stat",
        "season_code_mapped": season_code is not None,
        "season_code": season_code,
    }
    if season_id is None:
        return None, meta
    if season_code:
        label = f"Season {season_code}"
    else:
        # Raw ID fallback (explicit) when ID is non-numeric/unexpected.
        label = f"Season {_format_number(season_id) if _is_number(season_id) else season_id}"
    return label, meta


def _profile_core_sections(
    data: dict[str, Any],
    *,
    detailed: bool = False,
    catalog: Any = None,
) -> tuple[str, str | None, list[ProfileViewSection], dict[str, Any]]:
    raw_profile = data.get("profile")
    profile: dict[str, Any] = raw_profile if isinstance(raw_profile, dict) else {}
    raw_us = profile.get("user_stat")
    us: dict[str, Any] = raw_us if isinstance(raw_us, dict) else {}
    raw_season_us = profile.get("season_user_stat")
    season_us: dict[str, Any] = raw_season_us if isinstance(raw_season_us, dict) else {}
    if catalog is None:
        catalog = _load_profile_metadata_catalog_safe()

    username = _clean_text(profile.get("username")) or "Player"
    country = _clean_text(profile.get("country"))
    status = "Online" if profile.get("online") is True else ("Offline" if profile.get("online") is False else None)
    subtitle = " • ".join([p for p in [country, status] if p]) or None
    sections: list[ProfileViewSection] = []

    identity: list[str] = []
    if country:
        identity.append(f"Country: {country}")
    if status:
        identity.append(f"Status: {status}")
    info = _clean_text(profile.get("info"))
    _add_section(sections, "Identity", identity)
    if detailed and info:
        _add_section(sections, "Bio", [info])

    # ---- Best time (from profile.time_results[*].duration ms) ----
    time_results = _get_level_result_map(profile, "time_results", "timeResults")
    best_time = _joined_triple([
        _format_best_time_seconds(_level_value(time_results, "1", "duration")),
        _format_best_time_seconds(_level_value(time_results, "2", "duration")),
        _format_best_time_seconds(_level_value(time_results, "3", "duration")),
    ])

    # ---- Efficiency (from profile.eff_results[*].eff100, percent*100) ----
    eff_results = _get_level_result_map(profile, "eff_results", "effResults")
    efficiency = _joined_triple([
        _format_eff_percent(_level_value(eff_results, "1", "eff100")),
        _format_eff_percent(_level_value(eff_results, "2", "eff100")),
        _format_eff_percent(_level_value(eff_results, "3", "eff100")),
    ])

    progression: list[str] = []
    score = _pick_stat(us, "score")
    tr = _pick_stat(us, "tr")
    score_rank = _pick_stat(us, "scoreRank")
    rank_name = _derive_rank_name(score)
    if rank_name:
        # Verified mapping: build-1064 R21/g298 threshold on score.
        progression.append(f"Rank: {rank_name}")
    if score is not None:
        line = f"Trophies: {_format_number(score)}"
        if score_rank is not None:
            line += f" (TOP {_format_number(score_rank)})"
        elif tr is not None and detailed:
            # Legacy/fallback rank field when global TOP rank is absent.
            line += f" (Trophy rank {_format_number(tr)})"
        progression.append(line)
    elif tr is not None:
        progression.append(f"Trophy rank: {_format_number(tr)}")
    if best_time:
        progression.append(f"Best time: {best_time}")
    if efficiency:
        progression.append(f"Efficiency: {efficiency}")
    exp = _pick_stat(us, "exp")
    exp_all = _pick_stat(us, "expAll")
    all_talent_points = profile.get("all_talent_points") if isinstance(profile.get("all_talent_points"), (int, float)) and not isinstance(profile.get("all_talent_points"), bool) else None
    if exp is not None:
        line = f"Experience: {_format_number(exp)}"
        # Show talent points as secondary when present (matches profile UI reference pair).
        if all_talent_points is not None:
            line += f" / {_format_number(all_talent_points)}"
        elif exp_all is not None and exp_all != exp:
            line += f" / {_format_number(exp_all)}"
        progression.append(line)
    elif exp_all is not None:
        progression.append(f"Experience: {_format_number(exp_all)}")

    mastery = _joined_triple([
        _format_number(_pick_stat(us, "mastery1")) if _pick_stat(us, "mastery1") is not None else None,
        _format_number(_pick_stat(us, "mastery2")) if _pick_stat(us, "mastery2") is not None else None,
        _format_number(_pick_stat(us, "mastery3")) if _pick_stat(us, "mastery3") is not None else None,
    ])
    if mastery:
        progression.append(f"Mastery: {mastery}")

    win_streak = _joined_triple([
        _format_number(_pick_stat(us, "ws1")) if _pick_stat(us, "ws1") is not None else None,
        _format_number(_pick_stat(us, "ws2")) if _pick_stat(us, "ws2") is not None else None,
        _format_number(_pick_stat(us, "ws3")) if _pick_stat(us, "ws3") is not None else None,
    ])
    if win_streak:
        progression.append(f"Win streak: {win_streak}")

    arena_points = _pick_stat(us, "arenaPoints")
    if arena_points is not None:
        progression.append(f"Arena points: {_format_number(arena_points)}")

    diff = _pick_stat(us, "diff")
    if diff is not None:
        progression.append(f"Max difficulty: {_format_number(diff)}")

    # Endurance: prefer explicit duration-ms fields when present.
    # Fallback: endBestPoints is a score value rendered by client as remaining time (g230: 86400000 - points).
    # Evidence: index-1064.js g230 computes 864e5-points and renders h/m (short) or h:m:s.
    end_ms = _pick_stat(us, "endurance", "endBestDuration")
    end = format_duration_ms(end_ms)
    if not end:
        end = format_endurance_points(_pick_stat(us, "endBestPoints", "end1"), short=True)
    if end:
        progression.append(f"Endurance: {end}")

    _add_section(sections, "Profile", progression)

    # Detailed-only secondary stats (not shown as fake mastery/streak extras).
    details: list[str] = []
    wins = _pick_stat(us, "winsAll")
    games = _pick_stat(us, "games")
    if games is not None:
        line = f"Games: {_format_number(games)}"
        if wins is not None:
            line += f" (wins {_format_number(wins)}"
            wr = _pct(wins, games)
            if wr:
                line += f", {wr}"
            line += ")"
        details.append(line)
    elif wins is not None:
        details.append(f"Wins: {_format_number(wins)}")
    total_time = format_duration_ms(_pick_stat(us, "timeAll"))
    if total_time:
        details.append(f"Time played: {total_time}")
    arena_dur = format_duration_ms(_pick_stat(us, "arenaDuration"))
    if arena_dur and detailed:
        details.append(f"Arena time: {arena_dur}")
    diff_bbbv = _pick_stat(us, "diffBbbv")
    if diff_bbbv is not None and detailed:
        details.append(f"Max difficulty 3BV: {_format_number(diff_bbbv)}")
    end_pts = _pick_stat(us, "endBestPoints", "end1")
    end_fmt = format_endurance_points(end_pts, short=False)
    if end_pts is not None and detailed:
        line = f"Endurance points: {_format_number(end_pts)}"
        if end_fmt:
            line += f" (best {end_fmt} remaining)"
        # endDuration is present in observed payloads but no local evidence proves its unit/semantics.
        # Keep raw value labeled as unverified rather than guessing ms/s.
        end_dur = _pick_stat(us, "endDuration")
        if end_dur is not None and _is_number(end_dur):
            line += f" [endDuration={_format_number(end_dur)} (raw, unit unknown)]"
        details.append(line)
    if detailed:
        # keep per-mode details only in detailed mode, clearly labeled as records.
        for label, base in (("Mastery beginner best", "mastery1"), ("Mastery intermediate best", "mastery2"), ("Mastery expert best", "mastery3")):
            level = us.get(base)
            if level is not None:
                line = f"{label}: level {_format_number(level)}"
                dur = format_duration_ms(us.get(f"{base}Time"))
                if dur:
                    line += f", time {dur}"
                details.append(line)
        for label, base in (("Win streak beginner best", "ws1"), ("Win streak intermediate best", "ws2"), ("Win streak expert best", "ws3")):
            val = us.get(base)
            if val is not None:
                line = f"{label}: {_format_number(val)}"
                dur = format_duration_ms(us.get(f"{base}Time"))
                if dur:
                    line += f", time {dur}"
                details.append(line)
    _add_section(sections, "Details", details)

    competition: list[str] = []
    league = _pick_stat(us, "leagueName", "league")
    # leagueName is not present in observed GetUserDetailDataWS payloads; derive PvP league
    # from mmr using verified build-1064 formulas (index-1064.js): m71(mmr) -> rating,
    # tier = floor(rating/100), name key pvp_league_{tier}. Evidence only; no guessing.
    if league is not None:
        competition.append(f"League: {_clean_text(league)}")
    else:
        mmr_val = _pick_stat(us, "mmr")
        league_name, league_rating = _derive_pvp_league(mmr_val)
        if league_name is not None and league_rating is not None:
            competition.append(f"League: {league_name} ({_format_number(league_rating)})")
    season_label, season_meta = _resolve_season_display(profile, us)
    season_score = season_meta.get("season_score")
    season_event_items = season_meta.get("season_event_items")
    if season_label and (season_score is not None or season_event_items is not None):
        parts = []
        if season_score is not None:
            parts.append(_format_number(season_score))
        if season_event_items is not None:
            parts.append(_format_number(season_event_items))
        competition.append(f"{season_label}: {' / '.join(parts)}")
    elif season_label:
        competition.append(season_label)
    mmr = _pick_stat(us, "mmr")
    if mmr is not None and detailed:
        competition.append(f"MMR: {_format_number(mmr)}")
    coins_season = _pick_stat(us, "coinsSeason") if not season_us else _pick_stat(season_us, "coinsSeason", "coinsAll")
    if coins_season is not None and detailed:
        competition.append(f"Season coins: {_format_number(coins_season)}")
    _add_section(sections, "Competition", competition)

    # Equipment (equipped loadout). Name-first; unresolved IDs remain visible in labels.
    eq = us.get("eq") if isinstance(us.get("eq"), dict) else {}
    boosts = us.get("boosts") if isinstance(us.get("boosts"), dict) else {}
    equip_lines: list[str] = []
    if isinstance(eq, dict):
        for slot_key, item_id in eq.items():
            slot_name = SLOT_LABELS.get(str(slot_key), f"Slot {slot_key}")
            if item_id is None:
                if detailed:
                    equip_lines.append(f"{slot_name}: (empty)")
                continue
            card = _equipment_card_from_item(item_id, catalog=catalog, slot=slot_name, boosts=boosts)
            # Detailed profile view includes modifiers only when payload provides them (evidence-backed).
            equip_lines.extend(_format_equipment_lines(card, include_modifiers=detailed))
    _add_section(sections, "Equipment", equip_lines)

    # Resources summary. Compact mode aggregates unresolved entries;
    # detailed mode preserves each unknown item ID and quantity.
    items = us.get("items") if isinstance(us.get("items"), dict) else {}
    resource_lines: list[str] = []
    if isinstance(items, dict):
        priority = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29"]
        keys = [k for k in priority if k in items] + [k for k in items if k not in priority]
        limit = 10 if not detailed else 60
        known_keys: list[str] = []
        unknown_keys: list[str] = []
        for raw_id in keys:
            entry = resolve_item_display(raw_id, catalog=catalog, context="item")
            kind = str(entry.get("kind") or "item")
            # Skip equipment payload-like IDs in the resource summary; equipment section handles them.
            if kind in ("equipment", "equipment_item_type"):
                continue
            if entry.get("resolved"):
                known_keys.append(raw_id)
            else:
                unknown_keys.append(raw_id)
        # Compact mode shows a bounded subset of known resources; detailed shows all.
        display_known = known_keys[:limit] if not detailed else known_keys
        hidden_known = max(0, len(known_keys) - len(display_known))
        for raw_id in display_known:
            entry = resolve_item_display(raw_id, catalog=catalog, context="item")
            qty = items.get(raw_id)
            qty_text = _format_number(qty) if _is_number(qty) else str(qty)
            resource_lines.append(f"{entry['name']} x{qty_text}")
        if not detailed:
            # Aggregate unresolved entries in compact mode.
            if unknown_keys:
                resource_lines.append(f"Unknown items: {len(unknown_keys)} entries")
            if hidden_known > 0:
                resource_lines.append(f"+{hidden_known} more known items (use --detailed)")
        else:
            # Preserve full unresolved item list in detailed mode.
            for raw_id in unknown_keys:
                entry = resolve_item_display(raw_id, catalog=catalog, context="item")
                qty = items.get(raw_id)
                qty_text = _format_number(qty) if _is_number(qty) else str(qty)
                resource_lines.append(f"{entry['name']} x{qty_text}")

    _add_section(sections, "Resources", resource_lines)

    records: list[str] = []
    if detailed:
        # Wins breakdown (wins* fields). Best-game times from time_results[level].duration (ms)
        # where level IDs follow build-1064 level naming (1 Beg,2 Int,3 Exp,4 Custom,11-15 NG,50 PvP).
        level_for_mode = {
            "wins1": "1", "wins2": "2", "wins3": "3", "wins4": "4",
            "wins11": "11", "wins12": "12", "wins13": "13", "wins14": "14", "wins15": "15", "wins50": "50",
        }
        total = 0
        for key, label in MODE_LABELS.items():
            val = us.get(key)
            if _is_number(val) and val is not None:
                line = f"{label}: {_format_number(val)} wins"
                dur = _level_value(time_results, level_for_mode.get(key, ""), "duration")
                best = _format_best_time_seconds(dur)
                if best is not None:
                    line += f" (best {best}s)"
                records.append(line)
                total += int(val)
        wins_all = _pick_stat(us, "winsAll")
        if _is_number(wins_all):
            records.append(f"Total: {_format_number(wins_all)} wins")
        elif total:
            records.append(f"Total (listed): {_format_number(total)} wins")
    _add_section(sections, "Records & Wins" if detailed else "Highlights", records)

    season_label, season_meta = _resolve_season_display(profile, us)
    summary = {
        "username": username,
        "country": country,
        "status": status,
        "games": games,
        "wins": wins,
        "time_played_ms": _pick_stat(us, "timeAll"),
        "arena_points": arena_points,
        "max_difficulty": _pick_stat(us, "diff"),
        "endurance_best_ms": _pick_stat(us, "endurance", "endBestDuration", "endBest"),
        "endurance_best_points": _pick_stat(us, "endBestPoints"),
        "best_time": best_time,
        "efficiency": efficiency,
        "mastery": mastery,
        "win_streak": win_streak,
        "trophies": _pick_stat(us, "score"),
        "global_rank": _pick_stat(us, "scoreRank"),
        "season_id": season_meta.get("season_id"),
        "season_code": None,
        "season_score": season_meta.get("season_score"),
        "season_event_items": season_meta.get("season_event_items"),
        "season_wins": season_meta.get("season_wins"),
        "season_display": season_label,
    }
    return username, subtitle, sections, summary


def build_profile_show_view(
    data: dict[str, Any],
    *,
    detailed: bool = False,
    catalog: Any = None,
) -> dict[str, Any] | None:
    profile = data.get("profile")
    if not isinstance(profile, dict):
        return None
    username, subtitle, sections, summary = _profile_core_sections(
        data,
        detailed=detailed,
        catalog=catalog,
    )
    kind = "profile_show_detailed" if detailed else "profile_show"
    title = f"{username}"  # renderer adds labels
    return {
        "kind": kind,
        "title": title,
        "subtitle": subtitle,
        "sections": [s.to_dict() for s in sections],
        "meta": {"name_first": True, "human_hides_internal_ids": True, "detailed": detailed},
        "summary": json_ready(summary),
    }


def build_inventory_view(data: dict[str, Any], *, catalog: Any = None) -> dict[str, Any] | None:
    inv = data.get("inventory")
    if not isinstance(inv, dict):
        return None
    if catalog is None:
        catalog = _load_profile_metadata_catalog_safe()
    sections: list[ProfileViewSection] = []

    items = inv.get("items") if isinstance(inv.get("items"), dict) else {}
    groups: dict[str, list[str]] = {
        "Resources": [],
        "Gems": [],
        "Equipment Parts": [],
        "Arena Coins": [],
        "Arena Tickets": [],
        "Event Items": [],
        "Talents": [],
        "Equipment Items": [],
        "Other Items": [],
    }
    for raw_id, qty in (items or {}).items():
        entry = resolve_item_display(raw_id, catalog=catalog, context="item")
        kind = str(entry.get("kind") or "item")
        name = entry["name"]
        qty_text = _format_number(qty) if _is_number(qty) else str(qty)
        line = f"{name} x{qty_text}"
        if kind in ("gem", "gem_variant"):
            groups["Gems"].append(line)
        elif kind == "equipment_part":
            groups["Equipment Parts"].append(line)
        elif kind in ("arena_coin", "arena_coin_short"):
            groups["Arena Coins"].append(line)
        elif kind == "arena_ticket":
            groups["Arena Tickets"].append(line)
        elif kind == "event_item":
            groups["Event Items"].append(line)
        elif kind == "talent_name":
            groups["Talents"].append(line)
        elif kind in ("resource", "essence", "token", "emc_token", "wheel_bonus"):
            groups["Resources"].append(line)
        elif kind in ("equipment", "equipment_item_type"):
            rarity = entry.get("rarity")
            prefix = f"[{str(rarity).upper()}] " if rarity else ""
            detail = f" ({entry['details']})" if entry.get("details") else ""
            line = f"{prefix}{name} x{qty_text}{detail}"
            groups["Equipment Items"].append(line)
        else:
            groups["Other Items"].append(line)
    for g in (
        "Resources",
        "Gems",
        "Equipment Parts",
        "Arena Coins",
        "Arena Tickets",
        "Event Items",
        "Talents",
        "Equipment Items",
        "Other Items",
    ):
        _add_section(sections, g, groups[g])

    eq = inv.get("eq") if isinstance(inv.get("eq"), dict) else {}
    eq_lines: list[str] = []
    for slot_key, item_id in (eq or {}).items():
        slot_name = SLOT_LABELS.get(str(slot_key), f"Slot {slot_key}")
        if item_id is None:
            eq_lines.append(f"{slot_name}: (empty)")
            continue
        card = _equipment_card_from_item(item_id, catalog=catalog, slot=slot_name)
        eq_lines.extend(_format_equipment_lines(card))
    _add_section(sections, "Equipped", eq_lines)

    summary_lines = []
    if inv.get("user_coins") is not None:
        summary_lines.append(f"Coins: {_format_number(inv.get('user_coins'))}")
    _add_section(sections, "Summary", summary_lines)

    return {
        "kind": "profile_inventory",
        "title": "Inventory",
        "sections": [s.to_dict() for s in sections],
        "meta": {"name_first": True, "human_hides_internal_ids": True},
    }


def _format_equipment_inline(card: dict[str, Any], *, include_modifiers: bool = False) -> str:
    """Return the primary equipment line (backward-compatible)."""
    lines = _format_equipment_lines(card, include_modifiers=include_modifiers)
    return " ".join(lines).strip()


def _format_equipment_lines(card: dict[str, Any], *, include_modifiers: bool = False) -> list[str]:
    """Return primary + indented metadata continuation lines for an equipment card."""
    slot = card.get("slot")
    prefix = f"{slot}: " if slot else ""
    if card.get("empty"):
        return [f"{prefix}(empty)"]

    name = card.get("name") or "Unknown equipment"
    code = card.get("model_code")
    # Rarity is encoded in resolved name/color (when known); avoid redundant "[RARE]" prefix.
    primary = f"{prefix}{name}"
    if code:
        primary += f" ({code})"

    meta: list[str] = []
    up = card.get("upgrade_level")
    if up is not None:
        up_text = _format_number(up) if _is_number(up) else str(up)
        max_up = card.get("max_upgrade_level")
        if max_up is not None:
            max_text = _format_number(max_up) if _is_number(max_up) else str(max_up)
            meta.append(f"Upgraded: {up_text} of {max_text}")
        else:
            meta.append(f"Upgraded: {up_text}")

    q = card.get("quality")
    if q is not None:
        q_text = _format_number(q) if _is_number(q) else str(q)
        # Build-1064 UI displays equipment quality as percent in equipment contexts.
        if _is_number(q) and 0 <= float(q) <= 100:
            q_text = f"{q_text}%"
        meta.append(f"Quality: {q_text}")

    decoded = card.get("decoded") if isinstance(card.get("decoded"), dict) else None
    gem_label = None
    if isinstance(decoded, dict):
        gem_name = decoded.get("gem_name")
        gem_id = decoded.get("gem_id")
        if isinstance(gem_name, str) and gem_name:
            gem_label = f"{gem_name} (ID {gem_id})" if gem_id is not None else gem_name
        elif gem_id is not None:
            gem_label = profile_unknown_name("gem", gem_id)
    if gem_label:
        meta.append(f"Gem: {gem_label}")

    boosted = card.get("boosted")
    if boosted is not None:
        if isinstance(boosted, bool):
            meta.append(f"Boosted: {'yes' if boosted else 'no'}")
        elif _is_number(boosted):
            b = int(boosted)
            # Observed boosts map values are epoch-ms timestamps.
            if b > 10_000_000_000:
                try:
                    dt = datetime.fromtimestamp(b / 1000, tz=UTC).strftime("%Y-%m-%d")
                except (ValueError, OSError, OverflowError):
                    meta.append(f"Boosted: ts {_format_number(b)}")
                else:
                    meta.append(f"Boosted: until {dt} UTC")
            else:
                meta.append(f"Boosted: {_format_number(boosted)}")
        else:
            meta.append(f"Boosted: {boosted}")

    est = card.get("estimated_price")
    if est is not None:
        est_text = _format_number(est) if _is_number(est) else str(est)
        meta.append(f"Est. price: {est_text}")

    if card.get("details") and not include_modifiers and not gem_label:
        meta.append(str(card["details"]))

    lines = [primary]
    for m in meta:
        lines.append("    " + m)
    if include_modifiers:
        mods = card.get("modifiers") or []
        if mods:
            lines.append("    Modifiers: " + "; ".join(str(m) for m in mods))
        # No fake names/units/slot percentages for decoded prop indices: omit when unavailable.
        # Keep raw ID visible in detailed/equipment views when no model code is available.
        item_id = card.get("id")
        if item_id is not None and not code:
            lines.append(f"    ID: {item_id}")
    return lines


def build_equipment_view(data: dict[str, Any], *, catalog: Any = None) -> dict[str, Any] | None:
    eq = data.get("equipment")
    if not isinstance(eq, dict):
        return None
    if catalog is None:
        catalog = _load_profile_metadata_catalog_safe()
    sections: list[ProfileViewSection] = []

    slots = eq.get("slots")
    equipped_cards: list[dict[str, Any]] = []
    if isinstance(slots, dict):
        for slot_key, item in slots.items():
            slot_name = SLOT_LABELS.get(str(slot_key), f"Slot {slot_key}")
            equipped_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=slot_name))
    elif isinstance(slots, list):
        for idx, item in enumerate(slots):
            slot_name = SLOT_LABELS.get(str(idx), f"Slot {idx}")
            equipped_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=slot_name))

    if equipped_cards:
        lines: list[str] = []
        for c in equipped_cards:
            lines.extend(_format_equipment_lines(c, include_modifiers=True))
        _add_section(sections, "Equipped", lines)

    available = eq.get("availableEqItems") if "availableEqItems" in eq else eq.get("available_eq_items")
    available_cards: list[dict[str, Any]] = []
    if isinstance(available, list):
        for item in available:
            available_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=None))
    elif isinstance(available, dict):
        for item in available.values():
            available_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=None))

    if available_cards:
        lines2: list[str] = []
        for c in available_cards:
            lines2.extend(_format_equipment_lines(c, include_modifiers=True))
        _add_section(sections, "Available equipment", lines2)

    # preserve other useful top-level fields as compact summary (no raw dump)
    summary = []
    for key, label in (("refreshment", "Refreshment"), ("eliteAdded", "Elite added")):
        val = eq.get(key)
        if isinstance(val, (str, int, float, bool)):
            summary.append(f"{label}: {_format_number(val) if _is_number(val) else val}")
    _add_section(sections, "Summary", summary)

    return {
        "kind": "profile_equipment",
        "title": "Equipment",
        "sections": [s.to_dict() for s in sections],
        "equipped": json_ready(equipped_cards),
        "available": json_ready(available_cards),
        "meta": {"name_first": True, "human_hides_internal_ids": True},
    }


def build_talents_view(data: dict[str, Any], *, catalog: Any = None) -> dict[str, Any] | None:
    del catalog
    talents = data.get("talents")
    if not isinstance(talents, dict):
        return None
    sections: list[ProfileViewSection] = []
    lines: list[str] = []
    for k, v in talents.items():
        if isinstance(v, (str, int, float, bool)) and v not in (None, ""):
            lines.append(f"{k}: {_format_number(v) if _is_number(v) else v}")
    if not lines:
        # Provide a compact structural summary without raw dump.
        keys = list(talents.keys())
        if keys:
            lines.append(f"Sections: {', '.join(str(k) for k in keys[:12])}{'...' if len(keys) > 12 else ''}")
    _add_section(sections, "Talents", lines)
    return {
        "kind": "profile_talents",
        "title": "Talents",
        "sections": [s.to_dict() for s in sections],
        "meta": {"name_first": True, "human_hides_internal_ids": True},
    }


def build_profile_presentation(
    command: str,
    data: dict[str, Any],
    *,
    detailed: bool = False,
    catalog: Any = None,
) -> dict[str, Any] | None:
    if command == "profile.show":
        return build_profile_show_view(data, detailed=detailed, catalog=catalog)
    if command == "profile.inventory":
        return build_inventory_view(data, catalog=catalog)
    if command == "profile.equipment":
        return build_equipment_view(data, catalog=catalog)
    if command == "profile.talents":
        return build_talents_view(data, catalog=catalog)
    return None
