"""Output formatting, redaction-aware rendering, and CLI envelopes."""

from __future__ import annotations

import json
import sys
from typing import Any

from .context import json_ready


def emit_success(command: str, data: Any, *, as_json: bool) -> None:
    payload = {"ok": True, "command": command, "data": json_ready(data)}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    emit_human_profile_aware(command, payload["data"])


def emit_error(
    command: str,
    message: str,
    *,
    as_json: bool,
    error_code: str = "error",
    exit_code: int = 1,
    details: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "ok": False,
        "command": command,
        "error": {
            "code": error_code,
            "message": message,
            "exit_code": exit_code,
        },
    }
    if details:
        payload["error"]["details"] = json_ready(details)
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Error: {message}", file=sys.stderr)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _format_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _summarize_value(value: Any) -> str:
    if isinstance(value, dict):
        return f"object[{len(value)}]"
    if isinstance(value, list):
        return f"list[{len(value)}]"
    return _format_scalar(value)


def _render_human(value: Any, *, indent: int = 0, key: str | None = None) -> list[str]:
    prefix = "  " * indent
    label = f"{key}: " if key is not None else ""
    if isinstance(value, dict):
        lines: list[str] = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
        child_prefix = prefix if key is None else prefix + "  "
        if not value:
            lines.append(f"{child_prefix}(empty)")
            return lines
        for k, v in value.items():
            if isinstance(v, dict):
                if not v:
                    lines.append(f"{child_prefix}{k}: {{}}")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    lines.extend(_render_human(v, indent=indent + (2 if key is not None else 1)))
            elif isinstance(v, list):
                if not v:
                    lines.append(f"{child_prefix}{k}: []")
                elif all(_is_scalar(x) for x in v):
                    rendered = ", ".join(_format_scalar(json_ready(x)) for x in v)
                    lines.append(f"{child_prefix}{k}: [{rendered}]")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    for i, item in enumerate(v):
                        if _is_scalar(item):
                            lines.append(f"{child_prefix}  - {_format_scalar(json_ready(item))}")
                        elif isinstance(item, dict):
                            lines.append(f"{child_prefix}  - [{i}]")
                            lines.extend(_render_human(json_ready(item), indent=indent + (3 if key is not None else 2)))
                        elif isinstance(item, list):
                            lines.append(f"{child_prefix}  - [{i}] {_summarize_value(json_ready(item))}")
                            lines.extend(_render_human(json_ready(item), indent=indent + (3 if key is not None else 2)))
                        else:
                            lines.append(f"{child_prefix}  - {_format_scalar(json_ready(item))}")
            else:
                lines.append(f"{child_prefix}{k}: {_format_scalar(json_ready(v))}")
        return lines
    if isinstance(value, list):
        lines = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
            child_prefix = prefix + "  "
        else:
            child_prefix = prefix
        if not value:
            lines.append(f"{child_prefix}[]")
            return lines
        for i, item in enumerate(value):
            if _is_scalar(item):
                lines.append(f"{child_prefix}- {_format_scalar(json_ready(item))}")
            elif isinstance(item, dict):
                lines.append(f"{child_prefix}- [{i}]")
                lines.extend(_render_human(json_ready(item), indent=len(child_prefix) // 2 + 1))
            else:
                lines.append(f"{child_prefix}- {_summarize_value(json_ready(item))}")
        return lines
    return [f"{prefix}{label}{_format_scalar(json_ready(value))}"]


_PROFILE_STAT_LABELS = {
    "games": "Games",
    "winsAll": "Wins",
    "score": "Score",
    "exp": "XP",
    "expAll": "XP (all-time)",
    "coins": "Coins",
    "coinsAll": "Coins (all-time)",
    "coinsSeason": "Coins (season)",
    "gemsAll": "Gems (all-time)",
    "timeAll": "Time played (ms)",
    "bbbvAll": "3BV (all-time)",
    "bbbvActive": "3BV (active)",
    "effPoints": "Efficiency points",
    "effId": "Efficiency record ID",
    "timePoints": "Time points",
    "timeId": "Time record ID",
    "nfPoints": "No-flag points",
    "nfId": "No-flag record ID",
    "diff": "Difficulty points",
    "diffBbbv": "Difficulty 3BV",
    "diffId": "Difficulty record ID",
    "arenaPoints": "Arena points",
    "arenaDuration": "Arena duration (ms)",
    "masteryPoints": "Mastery points",
    "masteryTime": "Mastery time (ms)",
    "masteryId": "Mastery record ID",
    "wsPoints": "Win streak points",
    "wsTime": "Win streak time (ms)",
    "wsId": "Win streak record ID",
    "endBestPoints": "Endurance best points",
    "endBestId": "Endurance best record ID",
    "endNHPoints": "Endurance NH points",
    "endNHId": "Endurance NH record ID",
    "seasons": "Seasons",
    "lastSeason": "Last season",
    "mmr": "MMR",
    "xmmr": "XMMR",
    "tr": "Trophy rank",
    "rep": "Reputation",
    "activityTotal": "Activity total",
    "eventItems": "Event items",
    "questScoreAll": "Quest score (all-time)",
    "rewardsAll": "Rewards (all-time)",
}


def _profile_unknown_name(kind: str, raw_id: Any) -> str:
    return f"Unknown {kind} (ID: {raw_id})"


def _load_profile_metadata_catalog_safe():
    try:
        from ..profile_metadata import load_profile_metadata_catalog

        return load_profile_metadata_catalog()
    except Exception:  # noqa: BLE001 - best-effort rendering; never break CLI on metadata load issues
        return None


def _resolve_inventory_name(raw_id: Any, *, catalog: Any = None, context: str = "item") -> dict[str, Any]:
    """Resolve a name for human display without fabricating. Returns display metadata."""
    rid = "" if raw_id is None else str(raw_id)
    if catalog is None:
        catalog = _load_profile_metadata_catalog_safe()
    if catalog is None:
        return {
            "name": _profile_unknown_name(context, rid),
            "id": rid,
            "kind": context,
            "resolved": False,
            "status": "catalog_unavailable",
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
        # Equipment-like IDs: decode structurally only when they are actual encoded equipment candidates.
        if category == "encoded_equipment_item_type_candidate" or is_probably_encoded_equipment_item_type(rid):
            eq = resolve_equipment_item_type(rid, catalog=catalog)
            if eq.decoded.is_encoded_equipment:
                name = eq.rarity_type_name
                if not name:
                    # Name first but unresolved: explicit unknown label, never raw ID as name.
                    type_part = eq.type_name or _profile_unknown_name("equipment type", eq.decoded.type_id)
                    rarity_part = eq.rarity_name or _profile_unknown_name("rarity", eq.decoded.rarity_id)
                    name = f"{rarity_part} {type_part}".strip()
                attrs: list[str] = []
                if eq.decoded.quality is not None:
                    attrs.append(f"quality {eq.decoded.quality}")
                if eq.decoded.upgrade is not None:
                    attrs.append(f"upgrade {eq.decoded.upgrade}")
                if eq.decoded.perfect_level:
                    attrs.append(f"perfect {eq.decoded.perfect_level}")
                if eq.gem_name:
                    attrs.append(f"gem: {eq.gem_name}")
                elif eq.decoded.gem_id is not None:
                    attrs.append(f"gem: {_profile_unknown_name('gem', eq.decoded.gem_id)}")
                return {
                    "name": name,
                    "id": rid,
                    "kind": "equipment",
                    "resolved": bool(eq.rarity_type_name),
                    "status": "resolved" if eq.rarity_type_name else "partially_resolved",
                    "attributes": attrs,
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
            return {
                "name": meta.display_name,
                "id": rid,
                "kind": kind,
                "resolved": True,
                "status": meta.resolution_status.value,
                "provenance": {"catalog_build": meta.build, "catalog_locale": meta.locale, "evidence_level": meta.evidence_level},
            }
        kind = meta.category if meta.category and meta.category != "unknown" else context
        return {
            "name": _profile_unknown_name(kind, rid),
            "id": rid,
            "kind": kind,
            "resolved": False,
            "status": meta.resolution_status.value if hasattr(meta.resolution_status, "value") else str(meta.resolution_status),
            "provenance": {"catalog_build": meta.build, "catalog_locale": meta.locale, "evidence_level": meta.evidence_level},
        }
    except Exception:  # noqa: BLE001 - best-effort rendering; never break CLI on resolver issues
        return {
            "name": _profile_unknown_name(context, rid),
            "id": rid,
            "kind": context,
            "resolved": False,
            "status": "resolution_error",
        }


def _render_resolved_item_line(entry: dict[str, Any], *, quantity: Any = None, slot_label: str | None = None) -> str:
    name = str(entry.get("name") or _profile_unknown_name("item", entry.get("id")))
    parts: list[str] = []
    if slot_label:
        parts.append(f"{slot_label}: {name}")
    else:
        parts.append(name)
    if quantity is not None:
        parts.append(f"x{_format_scalar(json_ready(quantity))}")
    attrs = entry.get("attributes") or []
    if attrs:
        parts.append(f"({', '.join(str(a) for a in attrs)})")
    raw_id = entry.get("id")
    status = entry.get("status")
    resolved = bool(entry.get("resolved"))
    # Keep raw ID available but never as the name substitute.
    if raw_id not in (None, "") and not resolved:
        # Unknown labels already include the ID; avoid duplicate noise.
        if f"(ID: {raw_id})" not in name:
            parts.append(f"[id: {raw_id}]")
    elif raw_id not in (None, "") and resolved:
        parts.append(f"[id: {raw_id}]")
    if status and status not in ("resolved",):
        parts.append(f"[{status}]")
    return " ".join(parts)


def _collect_profile_sections(data: dict[str, Any]) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    profile = data.get("profile")
    if not isinstance(profile, dict):
        return sections

    # Identity
    identity: list[str] = []
    username = profile.get("username")
    if username is not None:
        identity.append(f"Username: {_format_scalar(json_ready(username))}")
    pid = profile.get("id", data.get("user_id"))
    if pid is not None:
        identity.append(f"User ID: {_format_scalar(json_ready(pid))}")
    for k, label in (("country", "Country"), ("online", "Online"), ("from_mobile", "Mobile"), ("info", "Info"), ("elite_at", "Elite at"), ("deleted_by", "Deleted by")):
        if k in profile:
            identity.append(f"{label}: {_format_scalar(json_ready(profile.get(k)))}")
    if identity:
        sections.append(("Identity", identity))

    us = profile.get("user_stat")
    if isinstance(us, dict):
        # General stats
        general: list[str] = []
        for key in ("games", "winsAll", "score", "exp", "expAll", "coins", "coinsAll", "coinsSeason", "gemsAll", "timeAll", "bbbvAll", "bbbvActive", "activityTotal", "questScoreAll", "rewardsAll", "tr", "rep", "mmr", "xmmr", "seasons", "lastSeason"):
            if key in us:
                general.append(f"{_PROFILE_STAT_LABELS.get(key, key)}: {_format_scalar(json_ready(us.get(key)))}")
        if general:
            sections.append(("General Statistics", general))

        # Win stats
        wins: list[str] = []
        for key in ("wins1", "wins2", "wins3", "wins4", "wins11", "wins12", "wins13", "wins14", "wins15", "winsNf", "wins50"):
            if key in us:
                wins.append(f"{key}: {_format_scalar(json_ready(us.get(key)))}")
        if wins:
            sections.append(("Wins Breakdown", wins))

        # Mastery
        mastery: list[str] = []
        for base, label in (("mastery1", "Mastery 1"), ("mastery2", "Mastery 2"), ("mastery3", "Mastery 3"), ("masteryL", "Mastery Legendary")):
            row: list[str] = []
            for suffix, sfx_label in (("", "level"), ("Time", "time ms"), ("Id", "record ID"), ("Points", "points"), ("Duration", "duration ms"), ("FinishedAt", "finished at")):
                k = f"{base}{suffix}"
                if k in us:
                    row.append(f"{sfx_label}={_format_scalar(json_ready(us.get(k)))}")
            if row:
                mastery.append(f"{label}: {', '.join(row)}")
        for key in ("masteryPoints", "masteryTime", "masteryId"):
            if key in us:
                mastery.append(f"{_PROFILE_STAT_LABELS.get(key, key)}: {_format_scalar(json_ready(us.get(key)))}")
        if mastery:
            sections.append(("Mastery", mastery))

        # Streaks
        streaks: list[str] = []
        for base, label in (("ws1", "Win Streak 1"), ("ws2", "Win Streak 2"), ("ws3", "Win Streak 3"), ("wsL", "Win Streak Legendary")):
            row = []
            for suffix, sfx_label in (("", "value"), ("Time", "time ms"), ("Id", "record ID"), ("Points", "points"), ("Duration", "duration ms"), ("FinishedAt", "finished at")):
                k = f"{base}{suffix}"
                if k in us:
                    row.append(f"{sfx_label}={_format_scalar(json_ready(us.get(k)))}")
            if row:
                streaks.append(f"{label}: {', '.join(row)}")
        for key in ("wsPoints", "wsTime", "wsId"):
            if key in us:
                streaks.append(f"{_PROFILE_STAT_LABELS.get(key, key)}: {_format_scalar(json_ready(us.get(key)))}")
        if streaks:
            sections.append(("Win Streaks", streaks))

        # Arena / league
        arena: list[str] = []
        for key in ("arenaPoints", "arenaDuration", "arenaCoinsAll"):
            if key in us:
                arena.append(f"{_PROFILE_STAT_LABELS.get(key, key)}: {_format_scalar(json_ready(us.get(key)))}")
        # also include arena coin counts from items via resources section; keep summary here
        if arena:
            sections.append(("Arena", arena))

        # Records / season-ish / other performance
        records: list[str] = []
        for key in ("timePoints", "timeId", "nfPoints", "nfId", "effPoints", "effId", "diff", "diffBbbv", "diffId", "endBestPoints", "endBestId", "endNHPoints", "endNHId", "end1", "end1Id", "end2", "end2Id", "end3", "end3Id"):
            if key in us:
                records.append(f"{_PROFILE_STAT_LABELS.get(key, key)}: {_format_scalar(json_ready(us.get(key)))}")
        if records:
            sections.append(("Records", records))

        # Equipment (equipped)
        catalog = _load_profile_metadata_catalog_safe()
        eq = us.get("eq")
        if isinstance(eq, dict) and eq:
            eq_lines: list[str] = []
            slot_labels = {"0": "Engine", "1": "Hull", "2": "Torpedoes", "3": "Radar", "4": "Sonar"}
            for slot_key, item_id in eq.items():
                slot_name = slot_labels.get(str(slot_key), f"Slot {slot_key}")
                if item_id is None:
                    eq_lines.append(f"{slot_name}: (empty)")
                    continue
                entry = _resolve_inventory_name(item_id, catalog=catalog, context="equipment")
                eq_lines.append(_render_resolved_item_line(entry, slot_label=slot_name))
            if eq_lines:
                sections.append(("Equipped Items", eq_lines))

        # Resources / inventory items
        items = us.get("items")
        if isinstance(items, dict) and items:
            groups: dict[str, list[str]] = {
                "Gems": [],
                "Equipment Parts": [],
                "Arena Coins": [],
                "Resources": [],
                "Equipment Items": [],
                "Other Items": [],
            }
            for raw_id, qty in items.items():
                entry = _resolve_inventory_name(raw_id, catalog=catalog, context="item")
                kind = str(entry.get("kind") or "item")
                line = _render_resolved_item_line(entry, quantity=qty)
                if kind == "gem":
                    groups["Gems"].append(line)
                elif kind == "equipment_part":
                    groups["Equipment Parts"].append(line)
                elif kind in ("arena_coin", "arena_coin_short"):
                    groups["Arena Coins"].append(line)
                elif kind in ("resource", "essence", "token", "emc_token"):
                    groups["Resources"].append(line)
                elif kind in ("equipment_item_type", "equipment"):
                    groups["Equipment Items"].append(line)
                else:
                    groups["Other Items"].append(line)
            for gname in ("Gems", "Resources", "Equipment Parts", "Arena Coins", "Equipment Items", "Other Items"):
                if groups[gname]:
                    sections.append((gname, groups[gname]))

        # Boosts summary (name-first where resolvable)
        boosts = us.get("boosts")
        if isinstance(boosts, dict) and boosts:
            boost_lines: list[str] = []
            for raw_id, value in boosts.items():
                entry = _resolve_inventory_name(raw_id, catalog=catalog, context="boost source")
                boost_lines.append(_render_resolved_item_line(entry, quantity=value))
            if boost_lines:
                sections.append(("Boosts (raw values)", boost_lines))

    # Extra/unknown profile fields not rendered above are still preserved in JSON; show note.
    return sections


def _emit_human_profile_show(data: Any) -> bool:
    if not isinstance(data, dict) or not isinstance(data.get("profile"), dict):
        return False
    sections = _collect_profile_sections(data)
    if not sections:
        return False

    print("Profile (name-first summary)")
    # Show resolution/session context up front.
    ctx_lines: list[str] = []
    for key in ("user_id_source", "session_source", "session_file", "user_id"):
        if key in data:
            ctx_lines.append(f"{key}: {_format_scalar(json_ready(data.get(key)))}")
    if ctx_lines:
        print("Context:")
        for line in ctx_lines:
            print(f"  {line}")

    for title, lines in sections:
        print(f"{title}:")
        for line in lines:
            print(f"  - {line}")

    # Preserve raw/unknown fields for transparency and backward-safe visibility.
    print("Raw details (redacted):")
    for line in _render_human(json_ready(data)):
        print(f"  {line}")
    return True


def _emit_human_profile_inventory(data: Any) -> bool:
    inv = data.get("inventory") if isinstance(data, dict) else None
    if not isinstance(inv, dict):
        return False
    catalog = _load_profile_metadata_catalog_safe()
    print("Inventory (name-first summary)")
    for key in ("user_id_source", "session_source", "session_file", "user_id"):
        if key in data:
            print(f"{key}: {_format_scalar(json_ready(data.get(key)))}")

    # Items
    items = inv.get("items")
    if isinstance(items, dict):
        print("Items:")
        if not items:
            print("  - (none)")
        else:
            for raw_id, qty in items.items():
                entry = _resolve_inventory_name(raw_id, catalog=catalog, context="item")
                print(f"  - {_render_resolved_item_line(entry, quantity=qty)}")
    # Equipment
    eq = inv.get("eq")
    if isinstance(eq, dict):
        print("Equipment:")
        if not eq:
            print("  - (none)")
        else:
            slot_labels = {"0": "Engine", "1": "Hull", "2": "Torpedoes", "3": "Radar", "4": "Sonar"}
            for slot_key, item_id in eq.items():
                slot_name = slot_labels.get(str(slot_key), f"Slot {slot_key}")
                if item_id is None:
                    print(f"  - {slot_name}: (empty)")
                    continue
                entry = _resolve_inventory_name(item_id, catalog=catalog, context="equipment")
                print(f"  - {_render_resolved_item_line(entry, slot_label=slot_name)}")

    # Other known fields
    for key in ("user_id", "user_coins", "tokens_used", "ct", "custom_talent_data"):
        if key in inv:
            v = inv.get(key)
            if isinstance(v, (dict, list)):
                print(f"{key}:")
                for line in _render_human(json_ready(v), indent=1):
                    print(line)
            else:
                print(f"{key}: {_format_scalar(json_ready(v))}")

    # Raw redacted
    print("Raw details (redacted):")
    for line in _render_human(json_ready(data)):
        print(f"  {line}")
    return True


def emit_human_profile_aware(command: str, data: Any) -> None:
    if command == "profile.show" and _emit_human_profile_show(data):
        return
    if command == "profile.inventory" and _emit_human_profile_inventory(data):
        return
    emit_human(data)


def emit_human(data: Any) -> None:
    if data is None:
        return
    rendered = json_ready(data)
    if isinstance(rendered, str):
        print(rendered)
        return
    if isinstance(rendered, (dict, list)):
        for line in _render_human(rendered):
            print(line)
        return
    print(_format_scalar(rendered))
