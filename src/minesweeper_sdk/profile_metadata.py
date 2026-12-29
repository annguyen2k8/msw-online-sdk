"""Build-specific profile metadata catalog (static-asset provenance).

This module exposes only metadata records backed by bundled static assets in this
repository. It does NOT fabricate item/equipment ID mappings and does NOT guess
names for unknown inventory itemType codes.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from functools import lru_cache
from importlib import resources
from typing import Any

_DEFAULT_CATALOG = "profile_metadata_catalog.en-1064.json"
LATEST_BUNDLED_CATALOG = "profile_metadata_catalog.en-1089.json"

# Observed build-1064 static ID lists (index-1064.js). Used only for conservative
# category classification; unknown IDs remain unknown (no guessing).
_OBSERVED_GEM_IDS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}
_OBSERVED_EQUIPMENT_PART_IDS = {"17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29"}
_OBSERVED_ARENA_COIN_IDS = {"40", "41", "42", "43", "44", "45", "46", "47", "48", "49", "50"}
_OBSERVED_EMC_TOKEN_IDS = {"51", "52", "53", "54", "55", "56", "57", "58"}
_OBSERVED_ESSENCE_IDS = {"300", "301", "302", "303", "304"}
_OBSERVED_RESOURCE_IDS = {"15", "16", "104", "110"}

# Observed build-1089 static ID lists (pairwise-disjoint with build-1064 sets).
_OBSERVED_JADE_VARIANT_IDS = {"31", "32", "33", "34", "35", "36", "37"}  # k.F77
_OBSERVED_TALENT_IDS = {str(i) for i in range(60, 96)} | {str(i) for i in range(320, 335)}  # k.T84
_OBSERVED_WHEEL_BONUS_IDS = {
    "341", "342", "343", "344", "346", "347", "348", "349", "350", "351", "352", "353",
}  # k.W75 + wheel_bonus_*
_OBSERVED_EVENT_ITEM_IDS = (
    {str(i) for base in range(355, 521, 15) for i in range(base, base + 13)}  # k.E80
    | {str(i) for i in range(535, 547)}  # k.E81
)
_OBSERVED_ARENA_TICKET_IDS = (
    {
        str(100 + arena_type * 10 + lvl)
        for arena_type in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 16, 17)
        for lvl in range(1, 9)
    }
    | {"281"}
)  # k.A91

INVENTORY_ENTITY_TYPES: tuple[str, ...] = (
    "gem",
    "equipment_part",
    "gem_variant",
    "arena_coin",
    "token",
    "talent_name",
    "resource",
    "arena_ticket",
    "essence",
    "wheel_bonus",
    "event_item",
)

_WINDOW_MESSAGES_RE = re.compile(r"window\.messages\s*=\s*(\{.*\})\s*;?\s*$", re.DOTALL)



class MetadataResolutionStatus(StrEnum):
    """Outcome of a metadata resolution attempt."""

    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    UNKNOWN_CATEGORY = "unknown_category"
    UNSUPPORTED_BUILD = "unsupported_build"
    LOCALE_UNAVAILABLE = "locale_unavailable"
    AMBIGUOUS_MAPPING = "ambiguous_mapping"


@dataclass(frozen=True, slots=True)
class InventoryMetadataResolution:
    """Safe metadata resolution result for an inventory/equipment ID.

    Never fabricates names. ``display_name`` is set only when a catalog record is
    resolved for the requested build/locale/category with non-conflicting mapping.
    """

    input_id: str
    category: str
    display_name: str | None = None
    build: str = ""
    locale: str = ""
    source: dict[str, Any] = field(default_factory=dict)
    provenance: MetadataProvenance | None = None
    evidence_level: str = "unknown"
    confidence: str = ""
    resolution_status: MetadataResolutionStatus = MetadataResolutionStatus.UNRESOLVED
    localization_key: str = ""
    notes: str = ""
    record: MetadataRecord | None = None
    candidates: tuple[MetadataRecord, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_id": self.input_id,
            "category": self.category,
            "display_name": self.display_name,
            "build": self.build,
            "locale": self.locale,
            "source": dict(self.source),
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
            "evidence_level": self.evidence_level,
            "confidence": self.confidence,
            "resolution_status": self.resolution_status.value,
            "localization_key": self.localization_key,
            "notes": self.notes,
            "record": self.record.to_dict() if self.record is not None else None,
            "candidates": [c.to_dict() for c in self.candidates],
        }


@dataclass(frozen=True, slots=True)
class MetadataProvenance:
    """Provenance for a metadata catalog or record."""

    build: str
    locale: str
    source_assets: tuple[dict[str, Any], ...] = ()
    git_evidence: str = ""
    method: str = ""
    constraints: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> MetadataProvenance:
        raw = data if isinstance(data, dict) else {}
        known = {"build", "locale", "source_assets", "git_evidence", "method", "constraints"}
        assets = raw.get("source_assets")
        return cls(
            build=str(raw.get("build") or ""),
            locale=str(raw.get("locale") or ""),
            source_assets=tuple(a for a in assets if isinstance(a, dict)) if isinstance(assets, list) else (),
            git_evidence=str(raw.get("git_evidence") or ""),
            method=str(raw.get("method") or ""),
            constraints=str(raw.get("constraints") or ""),
            extra={k: v for k, v in raw.items() if k not in known},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "build": self.build,
            "locale": self.locale,
            "source_assets": [dict(a) for a in self.source_assets],
            "git_evidence": self.git_evidence,
            "method": self.method,
            "constraints": self.constraints,
            **self.extra,
        }


@dataclass(frozen=True, slots=True)
class MetadataRecord:
    """Single metadata record with provenance/evidence labels."""

    entity_type: str
    entity_id: str
    display_name: str
    locale: str
    localization_key: str
    evidence_level: str  # verified | observed | inferred
    confidence: str
    source: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MetadataRecord:
        raw_source = data.get("source")
        return cls(
            entity_type=str(data.get("entity_type") or ""),
            entity_id=str(data.get("id") or ""),
            display_name=str(data.get("display_name") or ""),
            locale=str(data.get("locale") or ""),
            localization_key=str(data.get("localization_key") or ""),
            evidence_level=str(data.get("evidence_level") or "observed"),
            confidence=str(data.get("confidence") or ""),
            source=dict(raw_source) if isinstance(raw_source, dict) else {},
            notes=str(data.get("notes") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "id": self.entity_id,
            "display_name": self.display_name,
            "locale": self.locale,
            "localization_key": self.localization_key,
            "evidence_level": self.evidence_level,
            "confidence": self.confidence,
            "source": dict(self.source),
            "notes": self.notes,
        }


@dataclass(frozen=True, slots=True)
class MetadataCatalog:
    """Read-only metadata catalog loaded from a provenance-documented asset."""

    schema_version: int
    catalog_kind: str
    generated_at: str
    provenance: MetadataProvenance
    records: tuple[MetadataRecord, ...]
    stats: dict[str, Any] = field(default_factory=dict)
    _index: dict[tuple[str, str], MetadataRecord] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MetadataCatalog:
        raw_records = data.get("records")
        records = tuple(MetadataRecord.from_dict(r) for r in raw_records if isinstance(r, dict)) if isinstance(raw_records, list) else ()
        index = {(r.entity_type, str(r.entity_id)): r for r in records}
        raw_prov = data.get("provenance")
        raw_stats = data.get("stats")
        return cls(
            schema_version=int(data.get("schema_version") or 0),
            catalog_kind=str(data.get("catalog_kind") or ""),
            generated_at=str(data.get("generated_at") or ""),
            provenance=MetadataProvenance.from_dict(raw_prov if isinstance(raw_prov, dict) else None),
            records=records,
            stats=dict(raw_stats) if isinstance(raw_stats, dict) else {},
            _index=index,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "catalog_kind": self.catalog_kind,
            "generated_at": self.generated_at,
            "provenance": self.provenance.to_dict(),
            "records": [r.to_dict() for r in self.records],
            "stats": dict(self.stats),
        }

    def lookup(self, entity_type: str, entity_id: object) -> MetadataRecord | None:
        """Return metadata record for an exact (entity_type, id) or None."""
        if entity_id is None:
            return None
        return self._index.get((str(entity_type), str(entity_id)))

    def lookup_gem(self, gem_id: object) -> MetadataRecord | None:
        return self.lookup("gem", gem_id)

    def lookup_equipment_part(self, part_id: object) -> MetadataRecord | None:
        return self.lookup("equipment_part", part_id)

    def lookup_arena_coin(self, coin_id: object) -> MetadataRecord | None:
        return self.lookup("arena_coin", coin_id)

    def lookup_equipment_type(self, type_id: object) -> MetadataRecord | None:
        return self.lookup("equipment_type", type_id)

    def lookup_equipment_rarity(self, rarity_id: object) -> MetadataRecord | None:
        return self.lookup("equipment_rarity", rarity_id)

    def lookup_equipment_item_name(self, rarity_id: object, type_id: object) -> MetadataRecord | None:
        """Lookup localized rarity+type label (e.g. 'Common Engine').

        This is build/locale-specific static UI label evidence only. It does NOT
        identify an inventory item instance or decode encoded equipment itemType values.
        """
        if rarity_id is None or type_id is None:
            return None
        return self.lookup("equipment_item_name", f"{rarity_id}:{type_id}")

    def lookup_talent_name(self, talent_id: object) -> MetadataRecord | None:
        return self.lookup("talent_name", talent_id)

    def resolve_equipment_type_name(self, type_id: object) -> str | None:
        rec = self.lookup_equipment_type(type_id)
        return rec.display_name if rec else None

    def resolve_equipment_rarity_name(self, rarity_id: object) -> str | None:
        rec = self.lookup_equipment_rarity(rarity_id)
        return rec.display_name if rec else None

    def resolve_gem_name(self, gem_id: object) -> str | None:
        rec = self.lookup_gem(gem_id)
        return rec.display_name if rec else None

    def list_entity_types(self) -> tuple[str, ...]:
        """Return known entity types present in this catalog."""
        return tuple(sorted({r.entity_type for r in self.records}))

    def records_for(self, entity_type: str, entity_id: object) -> tuple[MetadataRecord, ...]:
        """Return all records matching (entity_type,id), preserving catalog order."""
        if entity_id is None:
            return ()
        et = str(entity_type)
        eid = str(entity_id)
        return tuple(r for r in self.records if r.entity_type == et and str(r.entity_id) == eid)

    def _base_resolution(
        self,
        *,
        input_id: object,
        category: str,
        status: MetadataResolutionStatus,
        notes: str = "",
        record: MetadataRecord | None = None,
        candidates: tuple[MetadataRecord, ...] = (),
    ) -> InventoryMetadataResolution:
        raw = "" if input_id is None else str(input_id)
        source: dict[str, Any] = {
            "catalog_kind": self.catalog_kind,
            "catalog_build": self.provenance.build,
            "catalog_locale": self.provenance.locale,
            "catalog_source_assets": [dict(a) for a in self.provenance.source_assets],
            "catalog_method": self.provenance.method,
        }
        if record is not None:
            source["record_source"] = dict(record.source)
            source["localization_key"] = record.localization_key
        return InventoryMetadataResolution(
            input_id=raw,
            category=str(category),
            display_name=record.display_name if (record is not None and status == MetadataResolutionStatus.RESOLVED) else None,
            build=self.provenance.build,
            locale=self.provenance.locale,
            source=source,
            provenance=self.provenance,
            evidence_level=record.evidence_level if record is not None else "unknown",
            confidence=record.confidence if record is not None else "",
            resolution_status=status,
            localization_key=record.localization_key if record is not None else "",
            notes=notes,
            record=record if status == MetadataResolutionStatus.RESOLVED else None,
            candidates=candidates,
        )

    def resolve_id(
        self,
        entity_type: str,
        entity_id: object,
        *,
        build: str | None = None,
        locale: str | None = None,
    ) -> InventoryMetadataResolution:
        """Resolve an ID against this catalog without fabricating names.

        Build/locale are checked against catalog provenance to avoid cross-build/locale
        misuse. Conflicting duplicate records are returned as AMBIGUOUS_MAPPING.
        """
        raw = "" if entity_id is None else str(entity_id)
        category = str(entity_type)
        if build is not None and str(build) != self.provenance.build:
            return self._base_resolution(
                input_id=raw,
                category=category,
                status=MetadataResolutionStatus.UNSUPPORTED_BUILD,
                notes=f"Catalog build {self.provenance.build!r} does not match requested build {str(build)!r}.",
            )
        if locale is not None and str(locale) != self.provenance.locale:
            return self._base_resolution(
                input_id=raw,
                category=category,
                status=MetadataResolutionStatus.LOCALE_UNAVAILABLE,
                notes=f"Catalog locale {self.provenance.locale!r} does not match requested locale {str(locale)!r}.",
            )
        if entity_id is None or raw == "":
            return self._base_resolution(
                input_id=raw,
                category=category,
                status=MetadataResolutionStatus.UNRESOLVED,
                notes="Missing/empty ID.",
            )

        candidates = self.records_for(category, raw)
        if not candidates:
            known_categories = set(self.list_entity_types())
            status = MetadataResolutionStatus.UNRESOLVED if category in known_categories else MetadataResolutionStatus.UNKNOWN_CATEGORY
            note = "No catalog record for this ID in known category." if status == MetadataResolutionStatus.UNRESOLVED else "Unknown category for this catalog."
            return self._base_resolution(input_id=raw, category=category, status=status, notes=note)

        names = {c.display_name for c in candidates}
        keys = {c.localization_key for c in candidates}
        if len(candidates) > 1 and (len(names) > 1 or len(keys) > 1):
            return self._base_resolution(
                input_id=raw,
                category=category,
                status=MetadataResolutionStatus.AMBIGUOUS_MAPPING,
                notes="Conflicting duplicate catalog records found for same category/id.",
                candidates=candidates,
            )

        rec = candidates[0]
        return self._base_resolution(
            input_id=raw,
            category=category,
            status=MetadataResolutionStatus.RESOLVED,
            notes=rec.notes,
            record=rec,
            candidates=candidates,
        )

    def resolve_many(
        self,
        entity_type: str,
        entity_ids: list[object] | tuple[object, ...],
        *,
        build: str | None = None,
        locale: str | None = None,
    ) -> list[InventoryMetadataResolution]:
        """Resolve multiple IDs; preserves input order and per-item status."""
        return [self.resolve_id(entity_type, eid, build=build, locale=locale) for eid in entity_ids]

    def query(
        self,
        *,
        entity_type: str | None = None,
        build: str | None = None,
        locale: str | None = None,
    ) -> list[MetadataRecord]:
        """Query catalog records with explicit build/locale guards.

        Returns empty list for unsupported build/locale to avoid cross-build mixing.
        """
        if build is not None and str(build) != self.provenance.build:
            return []
        if locale is not None and str(locale) != self.provenance.locale:
            return []
        if entity_type is None:
            return list(self.records)
        et = str(entity_type)
        return [r for r in self.records if r.entity_type == et]


@lru_cache(maxsize=8)
def _load_profile_metadata_catalog_cached(name: str) -> MetadataCatalog:
    path = resources.files("minesweeper_sdk.data").joinpath(name)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("metadata catalog must be a JSON object")
    return MetadataCatalog.from_dict(raw)


def parse_locale_messages_js(js_text: str) -> dict[str, str]:
    """Strictly extract the JSON object assigned to ``window.messages = {...};``.

    Parses solely with ``json.loads`` (never ``eval``). Raises ``ValueError``
    when the assignment is missing, invalid JSON, or not a dict with string keys.
    """
    if not isinstance(js_text, str):
        raise ValueError("locale JS payload must be a string")
    match = _WINDOW_MESSAGES_RE.search(js_text)
    if not match:
        raise ValueError("Could not find window.messages JSON object in locale JS")
    try:
        parsed = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in window.messages: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("window.messages must be a JSON object")
    out: dict[str, str] = {}
    for key, value in parsed.items():
        if not isinstance(key, str):
            raise ValueError("window.messages keys must be strings")
        if isinstance(value, (dict, list)) or value is None:
            continue
        out[key] = value if isinstance(value, str) else str(value)
    return out


def _record_sort_key(record: MetadataRecord) -> tuple[str, float, str]:
    num = int(record.entity_id) if record.entity_id.isdigit() else math.inf
    return (record.entity_type, num, record.entity_id)


def build_metadata_catalog_from_messages(
    messages: Mapping[str, str],
    *,
    build: str,
    locale: str = "en",
    source_assets: Sequence[dict[str, Any]] = (),
    method: str = "Extracted from window.messages JSON in locale JS bundle",
    constraints: str = "Build- and locale-specific static localization labels; not runtime-verified against live API.",
    generated_at: str | None = None,
) -> MetadataCatalog:
    """Deterministically build a ``MetadataCatalog`` from ``window.messages`` entries."""
    build_str = str(build)
    locale_str = str(locale)
    assets_tuple = tuple(dict(a) for a in source_assets)
    extracted_from = str(assets_tuple[0]["path"]) if assets_tuple and "path" in assets_tuple[0] else f"js/{locale_str}-{build_str}.js"

    def _make(
        entity_type: str,
        entity_id: str,
        display_name: str,
        localization_key: str,
        notes: str = "",
    ) -> MetadataRecord:
        return MetadataRecord(
            entity_type=entity_type,
            entity_id=entity_id,
            display_name=display_name,
            locale=locale_str,
            localization_key=localization_key,
            evidence_level="observed",
            confidence="high",
            source={
                "build": build_str,
                "locale": locale_str,
                "extracted_from": extracted_from,
            },
            notes=notes,
        )

    records: list[MetadataRecord] = []
    arena_types: list[tuple[int, str]] = []
    prefix_specs = (
        ("arena_coins_short_", "arena_coin_short", "Static locale key; short display variant"),
        ("arena_coins_", "arena_coin", "Static locale key from window.messages"),
        ("arena_type_", "arena_type", "Static locale key from window.messages"),
        ("equipment_parts_", "equipment_part", "Static locale key from window.messages"),
        ("equipment_rarity_", "equipment_rarity", "Static locale key from window.messages"),
        ("equipment_item_", "equipment_type", "Static locale key from window.messages"),
        ("essence_", "essence", "Static locale key from window.messages; not runtime-verified"),
        ("candy_", "event_item", "Static locale key from window.messages; not runtime-verified"),
        ("gem_", "gem", "Static locale key from window.messages"),
        ("pvp_league_", "pvp_league", "Static locale key from window.messages"),
        ("rank_", "rank", "Static locale key from window.messages"),
        ("talent_", "talent_name", "Static locale key from window.messages"),
        ("wheel_bonus_", "wheel_bonus", "Static locale key from window.messages; not runtime-verified"),
    )

    for key, raw_value in messages.items():
        value = str(raw_value)
        if key.startswith("equipment_item_"):
            rest = key[len("equipment_item_") :]
            if "_" in rest:
                parts = rest.split("_")
                if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                    records.append(
                        _make(
                            "equipment_item_name",
                            f"{parts[0]}:{parts[1]}",
                            value,
                            key,
                            "Static locale key; rarity:type label",
                        )
                    )
                    continue
        for prefix, entity_type, notes in prefix_specs:
            if key.startswith(prefix):
                suffix = key[len(prefix) :]
                if suffix.isdigit():
                    records.append(_make(entity_type, suffix, value, key, notes))
                    if entity_type == "arena_type":
                        arena_types.append((int(suffix), value))
                break

    for arena_type_id, arena_type_name in arena_types:
        for lvl in range(1, 9):
            ticket_id = str(100 + arena_type_id * 10 + lvl)
            records.append(
                _make(
                    "arena_ticket",
                    ticket_id,
                    f"L{lvl} {arena_type_name}",
                    f"arena_type_{arena_type_id}",
                    "Derived from _e.r171 formula: arena_type=(id-100)//10, level=(id-100)%10",
                )
            )

    if "gem_9" in messages:
        gem_9_name = str(messages["gem_9"])
        for vid in ("31", "32", "33", "34", "35", "36", "37"):
            records.append(
                _make(
                    "gem_variant",
                    vid,
                    gem_9_name,
                    "gem_9",
                    "k.F77 arena gem variant; rendered via It.render with gem_9 label",
                )
            )

    resource_note = "Static resource ID from _e.r171; not runtime-verified"
    records.append(_make("resource", "15", str(messages.get("activity_points") or "Activity"), "activity_points", resource_note))
    if "honor_points" in messages:
        records.append(_make("resource", "16", str(messages["honor_points"]), "honor_points", resource_note))
    if "vip_coins" in messages:
        records.append(_make("resource", "104", str(messages["vip_coins"]), "vip_coins", resource_note))
    records.append(_make("resource", "110", "USDT", "", resource_note))

    token_name = str(messages.get("emc_token") or "Minetoken")
    for tid in range(51, 59):
        records.append(_make("token", str(tid), token_name, "emc_token", "k.T83 EMC token; not runtime-verified"))

    records.sort(key=_record_sort_key)
    records_tuple = tuple(records)
    by_entity_type = dict(sorted(Counter(r.entity_type for r in records_tuple).items()))
    stats = {
        "total_records": len(records_tuple),
        "by_entity_type": by_entity_type,
    }
    provenance = MetadataProvenance(
        build=build_str,
        locale=locale_str,
        source_assets=assets_tuple,
        method=method,
        constraints=constraints,
    )
    index = {(r.entity_type, str(r.entity_id)): r for r in records_tuple}
    return MetadataCatalog(
        schema_version=1,
        catalog_kind="msw-profile-metadata",
        generated_at=generated_at or datetime.now(UTC).isoformat(),
        provenance=provenance,
        records=records_tuple,
        stats=stats,
        _index=index,
    )


def load_profile_metadata_catalog(name: str = _DEFAULT_CATALOG) -> MetadataCatalog:
    """Load a bundled profile metadata catalog by filename.

    The default catalog is extracted from local repo assets (`en-1064.js`) and is
    build/locale-specific. Unknown IDs must be handled by callers as unresolved.
    """
    return _load_profile_metadata_catalog_cached(str(name))


def load_latest_profile_metadata_catalog(locale: str = "en") -> MetadataCatalog:
    """Load the latest bundled profile metadata catalog for ``locale``."""
    if locale == "en":
        return load_profile_metadata_catalog(LATEST_BUNDLED_CATALOG)
    raise FileNotFoundError(f"No bundled metadata catalog for locale {locale!r}")


def classify_inventory_item_id(item_id: object) -> dict[str, Any]:
    """Classify a known-inventory ID category using build-1064 and build-1089 static evidence.

    Conservative: unknown IDs return category='unknown' without guessing names.
    Category labels are static-observed hints only.
    """
    raw = "" if item_id is None else str(item_id)
    if raw in _OBSERVED_GEM_IDS:
        return {"id": raw, "category": "gem", "entity_type": "gem", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_EQUIPMENT_PART_IDS:
        return {"id": raw, "category": "equipment_part", "entity_type": "equipment_part", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_ARENA_COIN_IDS:
        return {"id": raw, "category": "arena_coin", "entity_type": "arena_coin", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_EMC_TOKEN_IDS:
        return {"id": raw, "category": "token", "entity_type": "token", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_ESSENCE_IDS:
        return {"id": raw, "category": "essence", "entity_type": "essence", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_RESOURCE_IDS:
        return {"id": raw, "category": "resource", "entity_type": "resource", "evidence_level": "observed", "build": "1064"}
    if raw in _OBSERVED_JADE_VARIANT_IDS:
        return {"id": raw, "category": "gem_variant", "entity_type": "gem_variant", "evidence_level": "observed", "build": "1089"}
    if raw in _OBSERVED_TALENT_IDS:
        return {"id": raw, "category": "talent_name", "entity_type": "talent_name", "evidence_level": "observed", "build": "1089"}
    if raw in _OBSERVED_ARENA_TICKET_IDS:
        return {"id": raw, "category": "arena_ticket", "entity_type": "arena_ticket", "evidence_level": "observed", "build": "1089"}
    if raw in _OBSERVED_WHEEL_BONUS_IDS:
        return {"id": raw, "category": "wheel_bonus", "entity_type": "wheel_bonus", "evidence_level": "observed", "build": "1089"}
    if raw in _OBSERVED_EVENT_ITEM_IDS:
        return {"id": raw, "category": "event_item", "entity_type": "event_item", "evidence_level": "observed", "build": "1089"}
    if raw.isdigit():
        n = int(raw)
        if 4_000_000_000 <= n < 4_100_000_000:
            return {"id": raw, "category": "custom_talent_instance", "entity_type": "custom_talent_instance", "evidence_level": "observed", "build": "1064"}
        if 550 <= n < 4_000_000_000:
            return {"id": raw, "category": "encoded_equipment_item_type_candidate", "entity_type": "equipment_item_type", "evidence_level": "observed", "build": "1064"}
    return {"id": raw, "category": "unknown", "entity_type": "unknown", "evidence_level": "unknown", "build": "1064"}


def resolve_inventory_metadata(
    item_id: object,
    *,
    category: str | None = None,
    catalog: MetadataCatalog | None = None,
    build: str | None = None,
    locale: str | None = None,
) -> InventoryMetadataResolution:
    """Resolve inventory/equipment metadata for a single ID safely.

    - Uses build-1064 static evidence only (M13/M18 catalog + observed ID classes).
    - Never fabricates names.
    - Returns unresolved/unknown/unsupported/ambiguous statuses explicitly.
    - Does not decode equipment names here; use equipment_codec resolver for equipment type IDs.
    """
    cat = catalog or load_profile_metadata_catalog()
    raw = "" if item_id is None else str(item_id)

    # Build/locale guards first.
    if build is not None and str(build) != cat.provenance.build:
        return InventoryMetadataResolution(
            input_id=raw,
            category=str(category or "unknown"),
            build=str(build),
            locale=str(locale or ""),
            source={"requested_build": str(build), "catalog_build": cat.provenance.build},
            provenance=cat.provenance,
            resolution_status=MetadataResolutionStatus.UNSUPPORTED_BUILD,
            notes=f"Catalog build {cat.provenance.build!r} does not match requested build {str(build)!r}.",
        )
    if locale is not None and str(locale) != cat.provenance.locale:
        return InventoryMetadataResolution(
            input_id=raw,
            category=str(category or "unknown"),
            build=cat.provenance.build,
            locale=str(locale),
            source={"requested_locale": str(locale), "catalog_locale": cat.provenance.locale},
            provenance=cat.provenance,
            resolution_status=MetadataResolutionStatus.UNSUPPORTED_BUILD if build is not None and str(build) != cat.provenance.build else MetadataResolutionStatus.LOCALE_UNAVAILABLE,
            notes=f"Catalog locale {cat.provenance.locale!r} does not match requested locale {str(locale)!r}.",
        )

    cls = classify_inventory_item_id(raw)
    detected = str(cls.get("entity_type") or "unknown")
    requested = str(category) if category is not None else detected

    # Dynamic future-proof lookup: when category is not explicitly forced and the
    # static classifier returned unknown or only a heuristic equipment candidate,
    # check whether the provided catalog maps this ID directly under an inventory
    # entity type (e.g. a newly added candy/talent/arena ticket in a newer build).
    if category is None and detected in {"unknown", "equipment_item_type"} and raw != "":
        matching_types = [et for et in INVENTORY_ENTITY_TYPES if cat.records_for(et, raw)]
        if len(matching_types) == 1:
            dyn_et = matching_types[0]
            res = cat.resolve_id(dyn_et, raw, build=cat.provenance.build, locale=cat.provenance.locale)
            src = dict(res.source)
            src["classifier"] = cls
            src["dynamic_lookup"] = True
            return InventoryMetadataResolution(
                input_id=res.input_id,
                category=dyn_et,
                display_name=res.display_name,
                build=res.build,
                locale=res.locale,
                source=src,
                provenance=res.provenance,
                evidence_level=res.evidence_level,
                confidence=res.confidence,
                resolution_status=res.resolution_status,
                localization_key=res.localization_key,
                notes=res.notes,
                record=res.record,
                candidates=res.candidates,
            )
        if len(matching_types) > 1:
            all_candidates = tuple(r for et in matching_types for r in cat.records_for(et, raw))
            return InventoryMetadataResolution(
                input_id=raw,
                category="unknown",
                build=cat.provenance.build,
                locale=cat.provenance.locale,
                source={
                    "classifier": cls,
                    "dynamic_lookup": True,
                    "matching_entity_types": matching_types,
                },
                provenance=cat.provenance,
                evidence_level="unknown",
                resolution_status=MetadataResolutionStatus.AMBIGUOUS_MAPPING,
                notes=f"ID matches multiple inventory categories in catalog: {', '.join(matching_types)}.",
                candidates=all_candidates,
            )

    # Equipment itemType candidates must go through equipment_codec decode+resolve.
    if requested in {"equipment_item_type", "encoded_equipment_item_type_candidate"} or (
        category is None and detected == "equipment_item_type"
    ):
        from .equipment_codec import resolve_equipment_item_type

        eq = resolve_equipment_item_type(raw, catalog=cat)
        resolved = eq.decoded.is_encoded_equipment and bool(eq.rarity_type_name)
        status = MetadataResolutionStatus.RESOLVED if resolved else MetadataResolutionStatus.UNRESOLVED
        notes = eq.decoded.notes
        if eq.unresolved_reason:
            notes = (notes + "; " if notes else "") + f"unresolved={eq.unresolved_reason}"
        return InventoryMetadataResolution(
            input_id=raw,
            category="equipment_item_type",
            display_name=eq.rarity_type_name if resolved else None,
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={
                "catalog_build": cat.provenance.build,
                "catalog_locale": cat.provenance.locale,
                "decoder": "equipment_codec.resolve_equipment_item_type",
                "decoded": eq.decoded.to_dict(),
                "type_name": eq.type_name,
                "rarity_name": eq.rarity_name,
                "gem_name": eq.gem_name,
                "rarity_type_name": eq.rarity_type_name,
            },
            provenance=cat.provenance,
            evidence_level=eq.decoded.evidence_level,
            confidence="medium" if resolved else "",
            resolution_status=status,
            localization_key="",
            notes=notes,
        )

    # Custom talent instances are not named by this catalog.
    if requested == "custom_talent_instance" or (category is None and detected == "custom_talent_instance"):
        return InventoryMetadataResolution(
            input_id=raw,
            category="custom_talent_instance",
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={"classifier": cls},
            provenance=cat.provenance,
            evidence_level=str(cls.get("evidence_level") or "observed"),
            resolution_status=MetadataResolutionStatus.UNRESOLVED,
            notes="Custom talent instance IDs are instance-specific; no static name mapping in catalog.",
        )

    known = set(cat.list_entity_types()) | {"equipment_item_type", "custom_talent_instance", "encoded_equipment_item_type_candidate", "emc_token"}
    if category is not None and requested not in known:
        return InventoryMetadataResolution(
            input_id=raw,
            category=requested,
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={"classifier": cls, "requested_category": requested, "detected_category": detected},
            provenance=cat.provenance,
            evidence_level=str(cls.get("evidence_level") or "unknown"),
            resolution_status=MetadataResolutionStatus.UNKNOWN_CATEGORY,
            notes="Category not supported by this catalog.",
        )

    # If caller requested a category different from a definitively observed category, avoid silent mis-resolution.
    # Note: encoded_equipment_item_type_candidate is a heuristic range hint, not a definitive category.
    definitive_detected = detected not in {"unknown", "equipment_item_type", "encoded_equipment_item_type_candidate"}
    if category is not None and definitive_detected and requested != detected and not (requested == "arena_coin_short" and detected == "arena_coin"):
        return InventoryMetadataResolution(
            input_id=raw,
            category=requested,
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={"classifier": cls, "requested_category": requested, "detected_category": detected},
            provenance=cat.provenance,
            evidence_level=str(cls.get("evidence_level") or "unknown"),
            resolution_status=MetadataResolutionStatus.AMBIGUOUS_MAPPING,
            notes=f"Requested category {requested!r} conflicts with observed category {detected!r} for this ID.",
        )

    # Heuristic equipment-candidate range is ambiguous when a non-equipment category was requested.
    if category is not None and detected == "equipment_item_type" and requested not in {"equipment_item_type", "encoded_equipment_item_type_candidate"}:
        return InventoryMetadataResolution(
            input_id=raw,
            category=requested,
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={"classifier": cls, "requested_category": requested, "detected_category": detected},
            provenance=cat.provenance,
            evidence_level=str(cls.get("evidence_level") or "unknown"),
            resolution_status=MetadataResolutionStatus.AMBIGUOUS_MAPPING,
            notes=f"ID falls in heuristic encoded-equipment range; cannot safely resolve as {requested!r}.",
        )

    # Known categories can be resolved from catalog.
    if requested in {
        "gem",
        "gem_variant",
        "equipment_part",
        "arena_coin",
        "arena_coin_short",
        "arena_ticket",
        "token",
        "emc_token",
        "essence",
        "resource",
        "talent_name",
        "wheel_bonus",
        "event_item",
        "equipment_type",
        "equipment_rarity",
    }:
        lookup_category = "token" if requested == "emc_token" else requested
        res = cat.resolve_id(lookup_category, raw, build=cat.provenance.build, locale=cat.provenance.locale)
        # Preserve classifier in source for traceability.
        src = dict(res.source)
        src["classifier"] = cls
        return InventoryMetadataResolution(
            input_id=res.input_id,
            category=requested,
            display_name=res.display_name,
            build=res.build,
            locale=res.locale,
            source=src,
            provenance=res.provenance,
            evidence_level=res.evidence_level,
            confidence=res.confidence,
            resolution_status=res.resolution_status,
            localization_key=res.localization_key,
            notes=res.notes,
            record=res.record,
            candidates=res.candidates,
        )

    # Unknown category / unknown ID.
    if requested == "unknown" or detected == "unknown":
        known = set(cat.list_entity_types()) | {"equipment_item_type", "custom_talent_instance", "encoded_equipment_item_type_candidate", "emc_token"}
        status = MetadataResolutionStatus.UNKNOWN_CATEGORY if (category is not None and category not in known) else MetadataResolutionStatus.UNRESOLVED
        return InventoryMetadataResolution(
            input_id=raw,
            category=requested,
            build=cat.provenance.build,
            locale=cat.provenance.locale,
            source={"classifier": cls},
            provenance=cat.provenance,
            evidence_level="unknown",
            resolution_status=status,
            notes="No static metadata mapping for this ID/category." if status == MetadataResolutionStatus.UNRESOLVED else "Category not supported by this catalog.",
        )

    return InventoryMetadataResolution(
        input_id=raw,
        category=requested,
        build=cat.provenance.build,
        locale=cat.provenance.locale,
        source={"classifier": cls},
        provenance=cat.provenance,
        evidence_level=str(cls.get("evidence_level") or "unknown"),
        resolution_status=MetadataResolutionStatus.UNKNOWN_CATEGORY,
        notes="No resolver rule for this category.",
    )


def resolve_inventory_metadata_many(
    item_ids: list[object] | tuple[object, ...],
    *,
    category: str | None = None,
    catalog: MetadataCatalog | None = None,
    build: str | None = None,
    locale: str | None = None,
) -> list[InventoryMetadataResolution]:
    """Batch resolve IDs with per-item status (no all-or-nothing failure)."""
    cat = catalog or load_profile_metadata_catalog()
    return [resolve_inventory_metadata(i, category=category, catalog=cat, build=build, locale=locale) for i in item_ids]


def resolve_decoded_equipment_metadata(
    decoded_or_item_type: object,
    *,
    catalog: MetadataCatalog | None = None,
    build: str | None = None,
    locale: str | None = None,
) -> InventoryMetadataResolution:
    """Resolve metadata from a decoded equipment object or raw equipment itemType.

    Accepts:
    - raw encoded itemType value
    - EquipmentItemTypeDecoded-like object (has ``raw_item_type`` / ``to_dict``)
    - dict with decoded fields

    Uses equipment_codec static-code-observed decoder + catalog labels only.
    Never fabricates names.
    """
    cat = catalog or load_profile_metadata_catalog()
    # Build/locale guards
    if build is not None and str(build) != cat.provenance.build:
        return InventoryMetadataResolution(
            input_id=str(getattr(decoded_or_item_type, "raw_item_type", decoded_or_item_type) or ""),
            category="equipment_item_type",
            build=str(build),
            locale=str(locale or ""),
            source={"requested_build": str(build), "catalog_build": cat.provenance.build},
            provenance=cat.provenance,
            resolution_status=MetadataResolutionStatus.UNSUPPORTED_BUILD,
            notes=f"Catalog build {cat.provenance.build!r} does not match requested build {str(build)!r}.",
        )
    if locale is not None and str(locale) != cat.provenance.locale:
        return InventoryMetadataResolution(
            input_id=str(getattr(decoded_or_item_type, "raw_item_type", decoded_or_item_type) or ""),
            category="equipment_item_type",
            build=cat.provenance.build,
            locale=str(locale),
            source={"requested_locale": str(locale), "catalog_locale": cat.provenance.locale},
            provenance=cat.provenance,
            resolution_status=MetadataResolutionStatus.LOCALE_UNAVAILABLE,
            notes=f"Catalog locale {cat.provenance.locale!r} does not match requested locale {str(locale)!r}.",
        )

    raw_item_type = decoded_or_item_type
    if hasattr(decoded_or_item_type, "raw_item_type"):
        raw_item_type = decoded_or_item_type.raw_item_type
    elif isinstance(decoded_or_item_type, dict) and "raw_item_type" in decoded_or_item_type:
        raw_item_type = decoded_or_item_type.get("raw_item_type")
    return resolve_inventory_metadata(raw_item_type, category="equipment_item_type", catalog=cat, build=cat.provenance.build, locale=cat.provenance.locale)
