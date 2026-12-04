"""Build-specific profile metadata catalog (static-asset provenance).

This module exposes only metadata records backed by bundled static assets in this
repository. It does NOT fabricate item/equipment ID mappings and does NOT guess
names for unknown inventory itemType codes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Any

_DEFAULT_CATALOG = "profile_metadata_catalog.en-1064.json"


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
    def from_dict(cls, data: dict[str, Any] | None) -> "MetadataProvenance":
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
    def from_dict(cls, data: dict[str, Any]) -> "MetadataRecord":
        return cls(
            entity_type=str(data.get("entity_type") or ""),
            entity_id=str(data.get("id") or ""),
            display_name=str(data.get("display_name") or ""),
            locale=str(data.get("locale") or ""),
            localization_key=str(data.get("localization_key") or ""),
            evidence_level=str(data.get("evidence_level") or "observed"),
            confidence=str(data.get("confidence") or ""),
            source=dict(data.get("source")) if isinstance(data.get("source"), dict) else {},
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
    def from_dict(cls, data: dict[str, Any]) -> "MetadataCatalog":
        raw_records = data.get("records")
        records = tuple(MetadataRecord.from_dict(r) for r in raw_records if isinstance(r, dict)) if isinstance(raw_records, list) else ()
        index = {(r.entity_type, str(r.entity_id)): r for r in records}
        return cls(
            schema_version=int(data.get("schema_version") or 0),
            catalog_kind=str(data.get("catalog_kind") or ""),
            generated_at=str(data.get("generated_at") or ""),
            provenance=MetadataProvenance.from_dict(data.get("provenance") if isinstance(data.get("provenance"), dict) else None),
            records=records,
            stats=dict(data.get("stats")) if isinstance(data.get("stats"), dict) else {},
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
