"""Player-oriented profile view models for CLI presentation.

Builds semantic presentation models from existing CLI command data and existing
metadata resolvers. No network calls, no fabricated values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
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


def profile_unknown_name(kind: str, raw_id: Any) -> str:
    # Preserve explicit unknown label contract.
    return f"Unknown {kind} (ID: {raw_id})"


def _load_profile_metadata_catalog_safe():
    try:
        from ..profile_metadata import load_profile_metadata_catalog

        return load_profile_metadata_catalog()
    except Exception:  # noqa: BLE001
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
        except Exception:  # noqa: BLE001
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
    except Exception:  # noqa: BLE001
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


def _equipment_card_from_item(item: Any, *, catalog: Any = None, slot: str | None = None) -> dict[str, Any]:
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

    # Keep only evidence-backed fields.
    upgrade_level = _pick(payload, "upgradeLevel", "upgrade_level", "level", "upgrade")
    max_upgrade = _pick(payload, "maxUpgradeLevel", "max_upgrade_level", "maxLevel", "max_level")
    quality = _pick(payload, "quality")
    boosted = _pick(payload, "boosted", "boostedUntil", "boosted_until", "boostDuration", "boost_duration")
    est_price = _pick(payload, "estimatedPrice", "estimated_price", "estPrice", "price")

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


def _profile_core_sections(data: dict[str, Any], *, detailed: bool) -> tuple[str, str | None, list[ProfileViewSection], dict[str, Any]]:
    profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    us = profile.get("user_stat") if isinstance(profile.get("user_stat"), dict) else {}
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
    if detailed and info:
        identity.append(f"Bio: {info}")
    tr = _pick_stat(us, "tr")
    if tr is not None:
        identity.append(f"Trophy rank: {_format_number(tr)}")
    _add_section(sections, "Identity", identity)

    progression: list[str] = []
    exp = _pick_stat(us, "exp")
    if exp is not None:
        progression.append(f"Experience: {_format_number(exp)}")
    score = _pick_stat(us, "score")
    if score is not None:
        progression.append(f"Score: {_format_number(score)}")
    _add_section(sections, "Progression", progression)

    performance: list[str] = []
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
        performance.append(line)
    elif wins is not None:
        performance.append(f"Wins: {_format_number(wins)}")
    total_time = format_duration_ms(_pick_stat(us, "timeAll"))
    if total_time:
        performance.append(f"Time played: {total_time}")
    _add_section(sections, "Performance", performance)

    gameplay: list[str] = []
    if us.get("timePoints") is not None:
        line = f"Time: {_format_number(us.get('timePoints'))} pts"
        dur = format_duration_ms(us.get("timeDuration"))
        if dur:
            line += f" (best {dur})"
        gameplay.append(line)
    if us.get("effPoints") is not None:
        gameplay.append(f"Efficiency: {_format_number(us.get('effPoints'))} pts")
    if us.get("nfPoints") is not None:
        gameplay.append(f"No-flag: {_format_number(us.get('nfPoints'))} pts")
    if us.get("diff") is not None:
        line = f"Max difficulty: {_format_number(us.get('diff'))}"
        if us.get("diffBbbv") is not None:
            line += f" ({_format_number(us.get('diffBbbv'))} 3BV)"
        gameplay.append(line)
    end = format_duration_ms(_pick_stat(us, "endBest", "endurance", "endBestDuration"))
    end_pts = _pick_stat(us, "endBestPoints")
    if end or end_pts is not None:
        line = "Endurance: "
        if end:
            line += end
        elif end_pts is not None:
            line += f"{_format_number(end_pts)} pts"
        if end and end_pts is not None:
            line += f" ({_format_number(end_pts)} pts)"
        gameplay.append(line)
    _add_section(sections, "Gameplay", gameplay)

    mastery_streaks: list[str] = []
    for label, base in (("Mastery beginner", "mastery1"), ("Mastery intermediate", "mastery2"), ("Mastery expert", "mastery3")):
        level = us.get(base)
        if level is not None:
            line = f"{label}: {_format_number(level)}"
            dur = format_duration_ms(us.get(f"{base}Time"))
            if dur and detailed:
                line += f" ({dur})"
            mastery_streaks.append(line)
    for label, base in (("Streak beginner", "ws1"), ("Streak intermediate", "ws2"), ("Streak expert", "ws3")):
        val = us.get(base)
        if val is not None:
            line = f"{label}: {_format_number(val)}"
            dur = format_duration_ms(us.get(f"{base}Time"))
            if dur and detailed:
                line += f" ({dur})"
            mastery_streaks.append(line)
    _add_section(sections, "Mastery & Streaks", mastery_streaks)

    competition: list[str] = []
    arena_points = _pick_stat(us, "arenaPoints")
    if arena_points is not None:
        competition.append(f"Arena points: {_format_number(arena_points)}")
    arena_dur = format_duration_ms(_pick_stat(us, "arenaDuration"))
    if arena_dur and detailed:
        competition.append(f"Arena time: {arena_dur}")
    league = _pick_stat(us, "leagueName", "league")
    if league is not None:
        competition.append(f"League: {_clean_text(league)}")
    season = _pick_stat(us, "season", "currentSeason")
    if season is not None:
        competition.append(f"Season: {_format_number(season)}")
    mmr = _pick_stat(us, "mmr")
    if mmr is not None and detailed:
        competition.append(f"MMR: {_format_number(mmr)}")
    coins_season = _pick_stat(us, "coinsSeason")
    if coins_season is not None and detailed:
        competition.append(f"Season coins: {_format_number(coins_season)}")
    _add_section(sections, "Competition", competition)

    # Equipment (equipped loadout). Name-first; unresolved IDs remain visible in labels.
    eq = us.get("eq") if isinstance(us.get("eq"), dict) else {}
    equip_lines: list[str] = []
    if isinstance(eq, dict):
        for slot_key, item_id in eq.items():
            slot_name = SLOT_LABELS.get(str(slot_key), f"Slot {slot_key}")
            if item_id is None:
                if detailed:
                    equip_lines.append(f"{slot_name}: (empty)")
                continue
            card = _equipment_card_from_item(item_id, catalog=catalog, slot=slot_name)
            equip_lines.append(_format_equipment_inline(card))
    _add_section(sections, "Equipment", equip_lines)

    # Resources summary (compact). Unknown IDs remain explicit.
    items = us.get("items") if isinstance(us.get("items"), dict) else {}
    resource_lines: list[str] = []
    if isinstance(items, dict):
        # Show a compact, stable subset first; detailed shows more.
        priority = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29"]
        keys = [k for k in priority if k in items] + [k for k in items if k not in priority]
        limit = 10 if not detailed else 60
        for raw_id in keys[:limit]:
            entry = resolve_item_display(raw_id, catalog=catalog, context="item")
            kind = str(entry.get("kind") or "item")
            # Skip equipment payload-like IDs in compact resource summary; equipment section handles them.
            if kind in ("equipment", "equipment_item_type"):
                continue
            qty = items.get(raw_id)
            qty_text = _format_number(qty) if _is_number(qty) else str(qty)
            resource_lines.append(f"{entry['name']} x{qty_text}")
        hidden = max(0, len([k for k in keys if str(resolve_item_display(k, catalog=catalog, context='item').get('kind')) not in ('equipment','equipment_item_type')]) - len(resource_lines))
        if hidden > 0 and not detailed:
            resource_lines.append("+more items (use --detailed)")
    _add_section(sections, "Resources", resource_lines)

    records: list[str] = []
    if detailed:
        # Wins breakdown
        total = 0
        for key, label in MODE_LABELS.items():
            val = us.get(key)
            if _is_number(val):
                records.append(f"{label}: {_format_number(val)} wins")
                total += int(val)
        if total:
            records.append(f"Total (listed): {_format_number(total)} wins")
    _add_section(sections, "Records & Wins" if detailed else "Highlights", records)

    if detailed and info:
        _add_section(sections, "Bio", [info])

    summary = {
        "username": username,
        "country": country,
        "status": status,
        "games": games,
        "wins": wins,
        "time_played_ms": _pick_stat(us, "timeAll"),
        "arena_points": arena_points,
        "max_difficulty": _pick_stat(us, "diff"),
        "endurance_best": _pick_stat(us, "endBest", "endurance"),
        "endurance_best_points": end_pts,
    }
    return username, subtitle, sections, summary


def build_profile_show_view(data: dict[str, Any], *, detailed: bool = False) -> dict[str, Any] | None:
    profile = data.get("profile")
    if not isinstance(profile, dict):
        return None
    username, subtitle, sections, summary = _profile_core_sections(data, detailed=detailed)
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


def build_inventory_view(data: dict[str, Any]) -> dict[str, Any] | None:
    inv = data.get("inventory")
    if not isinstance(inv, dict):
        return None
    catalog = _load_profile_metadata_catalog_safe()
    sections: list[ProfileViewSection] = []

    items = inv.get("items") if isinstance(inv.get("items"), dict) else {}
    groups: dict[str, list[str]] = {
        "Resources": [],
        "Gems": [],
        "Equipment Parts": [],
        "Arena Coins": [],
        "Equipment Items": [],
        "Other Items": [],
    }
    for raw_id, qty in (items or {}).items():
        entry = resolve_item_display(raw_id, catalog=catalog, context="item")
        kind = str(entry.get("kind") or "item")
        name = entry["name"]
        qty_text = _format_number(qty) if _is_number(qty) else str(qty)
        line = f"{name} x{qty_text}"
        if kind == "gem":
            groups["Gems"].append(line)
        elif kind == "equipment_part":
            groups["Equipment Parts"].append(line)
        elif kind in ("arena_coin", "arena_coin_short"):
            groups["Arena Coins"].append(line)
        elif kind in ("resource", "essence", "token", "emc_token"):
            groups["Resources"].append(line)
        elif kind in ("equipment", "equipment_item_type"):
            rarity = entry.get("rarity")
            prefix = f"[{str(rarity).upper()}] " if rarity else ""
            detail = f" ({entry['details']})" if entry.get("details") else ""
            line = f"{prefix}{name} x{qty_text}{detail}"
            groups["Equipment Items"].append(line)
        else:
            groups["Other Items"].append(line)
    for g in ("Resources", "Gems", "Equipment Parts", "Arena Coins", "Equipment Items", "Other Items"):
        _add_section(sections, g, groups[g])

    eq = inv.get("eq") if isinstance(inv.get("eq"), dict) else {}
    eq_lines: list[str] = []
    for slot_key, item_id in (eq or {}).items():
        slot_name = SLOT_LABELS.get(str(slot_key), f"Slot {slot_key}")
        if item_id is None:
            eq_lines.append(f"{slot_name}: (empty)")
            continue
        card = _equipment_card_from_item(item_id, catalog=catalog, slot=slot_name)
        line = _format_equipment_inline(card)
        eq_lines.append(line)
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
    slot = card.get("slot")
    prefix = f"{slot}: " if slot else ""
    if card.get("empty"):
        return f"{prefix}(empty)"
    rarity = card.get("rarity")
    rarity_tag = f"[{str(rarity).upper()}] " if rarity else ""
    name = card.get("name") or "Unknown equipment"
    code = card.get("model_code")
    bits = [f"{prefix}{rarity_tag}{name}"]
    if code:
        bits.append(str(code))
    details = []
    eq_type = card.get("equipment_type")
    if eq_type:
        details.append(f"type {eq_type}")
    q = card.get("quality")
    if q is not None:
        details.append(f"quality {_format_number(q) if _is_number(q) else q}{'%' if _is_number(q) and float(q) <= 100 else ''}")
    up = card.get("upgrade_level")
    if up is not None:
        max_up = card.get("max_upgrade_level")
        details.append(f"upgrade {_format_number(up) if _is_number(up) else up}" + (f"/{_format_number(max_up) if _is_number(max_up) else max_up}" if max_up is not None else ""))
    boosted = card.get("boosted")
    if boosted is not None:
        if isinstance(boosted, bool):
            details.append("boosted" if boosted else "not boosted")
        elif _is_number(boosted):
            # Unknown unit; preserve value without guessing. Show as reported value.
            details.append(f"boost {_format_number(boosted)}")
        else:
            details.append(f"boost {boosted}")
    est = card.get("estimated_price")
    if est is not None:
        details.append(f"est. price {_format_number(est) if _is_number(est) else est}")
    if card.get("details") and not include_modifiers:
        details.append(str(card["details"]))
    if not card.get("resolved") and card.get("id") is not None and not include_modifiers:
        details.append(f"id {card['id']}")
    if details:
        bits.append(f"({'; '.join(details)})")
    if include_modifiers:
        mods = card.get("modifiers") or []
        if mods:
            bits.append(" | Modifiers: " + "; ".join(str(m) for m in mods))
        else:
            bits.append(" | Modifiers: unavailable")
        if not card.get("resolved") and card.get("id") is not None:
            bits.append(f" | id: {card['id']}")
    return " ".join(bits)


def build_equipment_view(data: dict[str, Any]) -> dict[str, Any] | None:
    eq = data.get("equipment")
    if not isinstance(eq, dict):
        return None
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
        _add_section(sections, "Equipped", [_format_equipment_inline(c, include_modifiers=True) for c in equipped_cards])

    available = eq.get("availableEqItems") if "availableEqItems" in eq else eq.get("available_eq_items")
    available_cards: list[dict[str, Any]] = []
    if isinstance(available, list):
        for item in available:
            available_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=None))
    elif isinstance(available, dict):
        for item in available.values():
            available_cards.append(_equipment_card_from_item(item, catalog=catalog, slot=None))

    if available_cards:
        _add_section(sections, "Available equipment", [_format_equipment_inline(c, include_modifiers=True) for c in available_cards])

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


def build_talents_view(data: dict[str, Any]) -> dict[str, Any] | None:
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


def build_profile_presentation(command: str, data: dict[str, Any], *, detailed: bool = False) -> dict[str, Any] | None:
    if command == "profile.show":
        return build_profile_show_view(data, detailed=detailed)
    if command == "profile.inventory":
        return build_inventory_view(data)
    if command == "profile.equipment":
        return build_equipment_view(data)
    if command == "profile.talents":
        return build_talents_view(data)
    return None
