"""Build-specific profile metadata catalog (static-asset provenance).

This module exposes only metadata records backed by bundled static assets in this
repository. It does NOT fabricate item/equipment ID mappings and does NOT guess
names for unknown inventory itemType codes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from importlib import resources
from typing import Any

_DEFAULT_CATALOG = "profile_metadata_catalog.en-1064.json"

# Observed build-1064 static ID lists (index-1064.js). Used only for conservative
# category classification; unknown IDs remain unknown (no guessing).
_OBSERVED_GEM_IDS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}
_OBSERVED_EQUIPMENT_PART_IDS = {"17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29"}
_OBSERVED_ARENA_COIN_IDS = {"40", "41", "42", "43", "44", "45", "46", "47", "48", "49", "50"}
_OBSERVED_EMC_TOKEN_IDS = {"51", "52", "53", "54", "55", "56", "57", "58"}
_OBSERVED_ESSENCE_IDS = {"300", "301", "302", "303", "304"}
_OBSERVED_RESOURCE_IDS = {"15", "16", "104", "110"}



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


def load_profile_metadata_catalog(name: str = _DEFAULT_CATALOG) -> MetadataCatalog:
    """Load a bundled profile metadata catalog by filename.

    The default catalog is extracted from local repo assets (`en-1064.js`) and is
    build/locale-specific. Unknown IDs must be handled by callers as unresolved.
    """
    return _load_profile_metadata_catalog_cached(str(name))


def classify_inventory_item_id(item_id: object) -> dict[str, Any]:
    """Classify a known-inventory ID category using build-1064 static evidence.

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
    if requested in {"gem", "equipment_part", "arena_coin", "arena_coin_short", "token", "emc_token", "essence", "resource", "talent_name", "equipment_type", "equipment_rarity"}:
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
