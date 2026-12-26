"""Build-1064 observed equipment itemType decoder.

Provenance / evidence:
- Source: local bundled asset `assets/index-1064.js` (build 1064 in this repo).
- Cross-reference: `i152`/`g286`/`P20`/`G23`/`P23`/`A29` logic observed in static client bundle.
- Locale labels resolved only via bundled M13 catalog (`profile_metadata_catalog.en-1064.json`).

Safety notes:
- This decoder is **observed/static-code-derived**, not runtime-verified against live
  `GetUserItemsWS`/`GetEquipmentDataWS` API fixtures (no redacted runtime fixtures in repo).
- It decodes encoded equipment itemType values only. It does NOT fabricate names for
  unknown IDs and does NOT claim semantic completeness for all inventory categories.
- Raw values must still be preserved by callers/models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .profile_metadata import MetadataCatalog, load_profile_metadata_catalog

# Observed constants from index-1064.js build 1064.
P20_ENCODED_BASE = 2205 * 21 * 21 * 21 * 15 * 11  # 3_369_383_325
_G23_GEM_IDS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}
_P23_PART_IDS = {"17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29"}
_A29_ARENA_COIN_IDS = {"40", "41", "42", "43", "44", "45", "46", "47", "48", "49", "50"}
_T28_TOKEN_IDS = {"51", "52", "53", "54", "55", "56", "57", "58"}
_E26_ESSENCE_OR_CANDY_RESOURCE_IDS = {"300", "301", "302", "303", "304"}  # essence ids observed in en-1064 + r112
_FIXED_RESOURCE_IDS = {"15", "16", "104", "110"}  # static UI resource ids observed in r112


def _g286_rarity(quality: int, upgrade: int) -> int:
    # Observed static formula (index-1064.js g286).
    if quality == 200:
        return 6
    r = quality - upgrade
    if r < 20:
        return 0
    if r < 40:
        return 1
    if r < 70:
        return 2
    if r <= 99:
        return 3
    if r <= 109:
        return 4
    return 5


@dataclass(frozen=True, slots=True)
class EquipmentItemTypeDecoded:
    """Decoded equipment itemType (build-1064 static-code-observed)."""

    raw_item_type: str
    item_type_int: int | None
    type_id: int | None = None
    gem_id: int | None = None
    upgrade: int | None = None
    quality: int | None = None
    rarity_id: int | None = None
    perfect_level: int | None = None
    props: dict[int, int] = field(default_factory=dict)
    gems: tuple[int, ...] = ()
    is_encoded_equipment: bool = False
    encoding_variant: str = "unknown"  # legacy_props|custom_perfect|unknown
    evidence_level: str = "observed"
    evidence_source: str = "assets/index-1064.js:i152/g286 (build 1064, static)"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_item_type": self.raw_item_type,
            "item_type_int": self.item_type_int,
            "type_id": self.type_id,
            "gem_id": self.gem_id,
            "upgrade": self.upgrade,
            "quality": self.quality,
            "rarity_id": self.rarity_id,
            "perfect_level": self.perfect_level,
            "props": {str(k): v for k, v in self.props.items()},
            "gems": list(self.gems),
            "is_encoded_equipment": self.is_encoded_equipment,
            "encoding_variant": self.encoding_variant,
            "evidence_level": self.evidence_level,
            "evidence_source": self.evidence_source,
            "notes": self.notes,
        }


@dataclass(frozen=True, slots=True)
class EquipmentItemResolution:
    """Safe resolution of an equipment itemType using observed decoder + M13 catalog."""

    decoded: EquipmentItemTypeDecoded
    type_name: str | None = None
    rarity_name: str | None = None
    gem_name: str | None = None
    rarity_type_name: str | None = None
    catalog_build: str = ""
    catalog_locale: str = ""
    unresolved_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "decoded": self.decoded.to_dict(),
            "type_name": self.type_name,
            "rarity_name": self.rarity_name,
            "gem_name": self.gem_name,
            "rarity_type_name": self.rarity_type_name,
            "catalog_build": self.catalog_build,
            "catalog_locale": self.catalog_locale,
            "unresolved_reason": self.unresolved_reason,
        }


def is_probably_encoded_equipment_item_type(item_type: object) -> bool:
    """Heuristic: numeric string/int that is not a known small category ID.

    This avoids mis-decoding known gem/part/coin/token IDs as equipment.
    Evidence is partial (static ID lists from build 1064), so result is only a hint.
    """
    raw = str(item_type) if item_type is not None else ""
    if not raw.isdigit():
        return False
    if raw in _G23_GEM_IDS | _P23_PART_IDS | _A29_ARENA_COIN_IDS | _T28_TOKEN_IDS:
        return False
    try:
        n = int(raw)
    except ValueError:
        return False
    # Observed in bundle (i178): equipment itemType IDs are >=550 and <4_000_000_000.
    return 550 <= n < 4_000_000_000


def decode_equipment_item_type(item_type: object) -> EquipmentItemTypeDecoded:
    """Decode an encoded equipment itemType using build-1064 observed formula.

    Conservative behavior:
    - Returns structural decode only for values classifiable as equipment itemType
      candidates by observed static range (`i178`: >=550 and <4_000_000_000).
    - Non-candidate numeric/other values return an explicit unclassified result
      (no fabricated structural semantics). Callers must preserve raw IDs.
    """
    raw = str(item_type) if item_type is not None else ""
    try:
        t = int(raw)
    except (TypeError, ValueError):
        return EquipmentItemTypeDecoded(
            raw_item_type=raw,
            item_type_int=None,
            is_encoded_equipment=False,
            encoding_variant="unknown",
            notes="itemType is not an integer; no decoding applied",
        )

    if not is_probably_encoded_equipment_item_type(raw):
        return EquipmentItemTypeDecoded(
            raw_item_type=raw,
            item_type_int=t,
            is_encoded_equipment=False,
            encoding_variant="unclassified_not_equipment_item_type",
            notes=(
                "Value is outside observed equipment itemType candidate range (i178: >=550 and <4_000_000_000) "
                "or matches known non-equipment category ID; structural decode not applied."
            ),
        )

    props: dict[int, int] = {}
    gems: list[int] = []
    quality = 0
    rarity = 0
    perfect_level = 0
    gem = 0
    upgrade = 0
    type_id = t % 5
    variant = "legacy_props"

    if t >= P20_ENCODED_BASE:
        # Observed custom/perfect encoding branch (i152).
        quality = 100
        gem_mask = (t - P20_ENCODED_BASE - type_id) // 5
        for d in range(15):
            if (gem_mask & (1 << d)) != 0:
                gems.append(d + 1)
                if d == 14:
                    quality += 15
                    perfect_level += 3
                elif d >= 10:
                    quality += 10
                    perfect_level += 2
                else:
                    quality += 5
                    perfect_level += 1
        props = {0: 20, 1: 20, 2: 20, 3: 20, 4: 20}
        rarity = _g286_rarity(quality, upgrade)
        variant = "custom_perfect"
    else:
        if t % (2205 * 21 * 21 * 21) >= 20420500:
            perfect_level = 1
        r = (t % 105) // 5
        a = (t % 2205) // 105
        n = (t % (2205 * 21)) // 2205
        o = (t % (2205 * 21 * 21)) // (2205 * 21)
        p = (t % (2205 * 21 * 21 * 21)) // (2205 * 21 * 21)
        gem = (t % (2205 * 21 * 21 * 21 * 15)) // (2205 * 21 * 21 * 21) + 1
        upgrade = (t % (2205 * 21 * 21 * 21 * 15 * 11)) // (2205 * 21 * 21 * 21 * 15)
        for key, val in ((0, r), (1, a), (2, n), (3, o), (4, p)):
            if val:
                props[key] = val
                quality += val
        quality += upgrade
        rarity = _g286_rarity(quality, upgrade)
        variant = "legacy_props"

    return EquipmentItemTypeDecoded(
        raw_item_type=raw,
        item_type_int=t,
        type_id=type_id,
        gem_id=gem or None,
        upgrade=upgrade,
        quality=quality,
        rarity_id=rarity,
        perfect_level=perfect_level,
        props=props,
        gems=tuple(gems),
        is_encoded_equipment=True,
        encoding_variant=variant,
        notes=(
            "Decoded via observed build-1064 static formula; not runtime-verified against live API fixtures. "
            "Use as structural metadata only; preserve raw itemType."
        ),
    )


def resolve_equipment_item_type(
    item_type: object,
    *,
    catalog: MetadataCatalog | None = None,
) -> EquipmentItemResolution:
    """Decode an equipment itemType and attach M13 catalog labels when available.

    Never fabricates names. Unknown/unmapped labels remain None.
    """
    cat = catalog or load_profile_metadata_catalog()
    decoded = decode_equipment_item_type(item_type)
    if not decoded.is_encoded_equipment:
        return EquipmentItemResolution(
            decoded=decoded,
            catalog_build=cat.provenance.build,
            catalog_locale=cat.provenance.locale,
            unresolved_reason="not_classified_as_encoded_equipment_item_type",
        )

    type_name = cat.resolve_equipment_type_name(decoded.type_id)
    rarity_name = cat.resolve_equipment_rarity_name(decoded.rarity_id)
    gem_name = cat.resolve_gem_name(decoded.gem_id) if decoded.gem_id is not None else None
    rarity_type = cat.lookup_equipment_item_name(decoded.rarity_id, decoded.type_id)
    unresolved = []
    if type_name is None:
        unresolved.append("type_name")
    if rarity_name is None:
        unresolved.append("rarity_name")
    if decoded.gem_id is not None and gem_name is None:
        unresolved.append("gem_name")
    if rarity_type is None:
        unresolved.append("rarity_type_name")
    return EquipmentItemResolution(
        decoded=decoded,
        type_name=type_name,
        rarity_name=rarity_name,
        gem_name=gem_name,
        rarity_type_name=rarity_type.display_name if rarity_type else None,
        catalog_build=cat.provenance.build,
        catalog_locale=cat.provenance.locale,
        unresolved_reason=",".join(unresolved) if unresolved else None,
    )


def classify_inventory_item_id(item_id: object) -> dict[str, Any]:
    """Classify a known-inventory ID category using build-1064 static ID lists.

    This is a lightweight helper for observed categories only; unknown IDs return
    category='unknown' without guessing.
    """
    raw = str(item_id) if item_id is not None else ""
    if raw in _G23_GEM_IDS:
        return {"id": raw, "category": "gem", "evidence_level": "observed", "build": "1064"}
    if raw in _P23_PART_IDS:
        return {"id": raw, "category": "equipment_part", "evidence_level": "observed", "build": "1064"}
    if raw in _A29_ARENA_COIN_IDS:
        return {"id": raw, "category": "arena_coin", "evidence_level": "observed", "build": "1064"}
    if raw in _T28_TOKEN_IDS:
        return {"id": raw, "category": "token", "evidence_level": "observed", "build": "1064"}
    if raw in _E26_ESSENCE_OR_CANDY_RESOURCE_IDS:
        return {"id": raw, "category": "essence", "evidence_level": "observed", "build": "1064"}
    if raw in _FIXED_RESOURCE_IDS:
        return {"id": raw, "category": "resource", "evidence_level": "observed", "build": "1064"}
    if raw.isdigit():
        n = int(raw)
        if 4_000_000_000 <= n < 4_100_000_000:
            return {"id": raw, "category": "custom_talent_instance", "evidence_level": "observed", "build": "1064"}
        if 550 <= n < 4_000_000_000:
            return {"id": raw, "category": "encoded_equipment_item_type_candidate", "evidence_level": "observed", "build": "1064"}
    return {"id": raw, "category": "unknown", "evidence_level": "unknown", "build": "1064"}
