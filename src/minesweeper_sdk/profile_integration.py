"""Pure-data profile integration layer (M20).

Combines existing profile snapshot/model objects without network calls, without
mutating source objects, and without fabricating missing values. Provenance and
conflicts are preserved explicitly.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any, Mapping

from .domains.equipment import EquipmentQualityInfo, SkillPointsTable, UserItemsInventory
from .equipment_codec import resolve_equipment_item_type
from .models import (
    CustomTalentDetail,
    CustomTalentsSnapshot,
    EquipmentSnapshot,
    MercySystemSnapshot,
    PlayerProfile,
    TablePage,
    TalentPointsTableSnapshot,
    TalentsSnapshot,
    UserProfileSummary,
)
from .profile_metadata import (
    InventoryMetadataResolution,
    MetadataCatalog,
    MetadataResolutionStatus,
    load_profile_metadata_catalog,
    resolve_inventory_metadata,
)

# Evidence classes are descriptive labels, not runtime proof unless explicitly backed.
EVIDENCE_RUNTIME_RESPONSE_VERIFIED = "runtime_response_verified"
EVIDENCE_STATIC_DERIVED = "static_derived"
EVIDENCE_STATIC_OBSERVED = "static_observed"
EVIDENCE_UNKNOWN = "unknown"


class ProfileValueState(StrEnum):
    PRESENT = "present"
    MISSING = "missing"      # field/key absent from source
    NULL = "null"            # field/key present with null value
    UNKNOWN = "unknown"      # source/value exists but semantics/schema unknown
    UNRESOLVED = "unresolved"  # reference exists but cannot be resolved with available evidence
    CONFLICT = "conflict"    # multiple sources provide different values


@dataclass(frozen=True, slots=True)
class ProfileSourceRef:
    """Non-secret provenance for a source snapshot."""

    endpoint: str
    evidence: str
    build: str | None = None
    locale: str | None = None
    captured_at: str | None = None
    source_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ProfileFieldProvenance:
    """Provenance for one observed field value."""

    source: ProfileSourceRef
    path: str
    present: bool
    value_state: ProfileValueState
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["value_state"] = self.value_state.value
        return d


@dataclass(frozen=True, slots=True)
class ProfileConflict:
    """Conflict between values from different sources/paths."""

    field: str
    candidates: tuple[dict[str, Any], ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "candidates": [dict(c) for c in self.candidates],
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class IntegratedField:
    """Merged view for a field. Never discards source candidates."""

    field: str
    state: ProfileValueState
    value: Any = None
    candidates: tuple[dict[str, Any], ...] = ()
    chosen_from: ProfileFieldProvenance | None = None
    conflicts: tuple[ProfileConflict, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "state": self.state.value,
            "value": self.value,
            "candidates": [dict(c) for c in self.candidates],
            "chosen_from": self.chosen_from.to_dict() if self.chosen_from else None,
            "conflicts": [c.to_dict() for c in self.conflicts],
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class IntegratedInventoryItem:
    """Inventory item reference with preserved raw ID and optional metadata resolution."""

    raw_id: Any
    source: ProfileSourceRef
    path: str
    count: Any = None
    count_state: ProfileValueState = ProfileValueState.UNKNOWN
    metadata: InventoryMetadataResolution | None = None
    raw: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_id": self.raw_id,
            "source": self.source.to_dict(),
            "path": self.path,
            "count": self.count,
            "count_state": self.count_state.value,
            "metadata": self.metadata.to_dict() if self.metadata else None,
            "raw": self.raw,
        }


@dataclass(frozen=True, slots=True)
class IntegratedEquipmentSlot:
    """Equipment slot view preserving raw slot/item data and optional decode metadata."""

    slot_key: str
    source: ProfileSourceRef
    path: str
    raw_item: Any = None
    item_state: ProfileValueState = ProfileValueState.UNKNOWN
    decoded_equipment: dict[str, Any] | None = None
    metadata: InventoryMetadataResolution | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "slot_key": self.slot_key,
            "source": self.source.to_dict(),
            "path": self.path,
            "raw_item": self.raw_item,
            "item_state": self.item_state.value,
            "decoded_equipment": dict(self.decoded_equipment) if isinstance(self.decoded_equipment, dict) else self.decoded_equipment,
            "metadata": self.metadata.to_dict() if self.metadata else None,
        }


@dataclass(frozen=True, slots=True)
class IntegratedProfile:
    """Integrated, provenance-preserving profile view.

    Source snapshots are preserved as-is. No field is fabricated. Conflicts are
    represented explicitly and do not silently pick a canonical source.
    """

    sources: tuple[ProfileSourceRef, ...] = ()
    fields: dict[str, IntegratedField] = field(default_factory=dict)
    inventory_items: tuple[IntegratedInventoryItem, ...] = ()
    equipment_slots: tuple[IntegratedEquipmentSlot, ...] = ()
    available_equipment: tuple[IntegratedInventoryItem, ...] = ()
    conflicts: tuple[ProfileConflict, ...] = ()
    unresolved: tuple[dict[str, Any], ...] = ()
    unknowns: tuple[dict[str, Any], ...] = ()
    source_detail: PlayerProfile | None = None
    source_info: UserProfileSummary | None = None
    source_items: UserItemsInventory | None = None
    source_equipment: EquipmentSnapshot | None = None
    source_talents: TalentsSnapshot | None = None
    source_custom_talents: CustomTalentsSnapshot | None = None
    source_custom_talent_detail: CustomTalentDetail | None = None
    source_mercy: MercySystemSnapshot | None = None
    source_talent_points: TalentPointsTableSnapshot | None = None
    source_skill_points: SkillPointsTable | None = None
    source_eq_quality: EquipmentQualityInfo | None = None
    source_user_worth: TablePage | None = None
    source_user_result_my: TablePage | None = None
    source_user_result_news: TablePage | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sources": [s.to_dict() for s in self.sources],
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "inventory_items": [i.to_dict() for i in self.inventory_items],
            "equipment_slots": [s.to_dict() for s in self.equipment_slots],
            "available_equipment": [i.to_dict() for i in self.available_equipment],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "unresolved": [dict(u) for u in self.unresolved],
            "unknowns": [dict(u) for u in self.unknowns],
            "source_detail": self.source_detail.to_dict() if self.source_detail else None,
            "source_info": self.source_info.to_dict() if self.source_info else None,
            "source_items": self.source_items.to_dict() if self.source_items else None,
            "source_equipment": self.source_equipment.to_dict() if self.source_equipment else None,
            "source_talents": self.source_talents.to_dict() if self.source_talents else None,
            "source_custom_talents": self.source_custom_talents.to_dict() if self.source_custom_talents else None,
            "source_custom_talent_detail": self.source_custom_talent_detail.to_dict() if self.source_custom_talent_detail else None,
            "source_mercy": self.source_mercy.to_dict() if self.source_mercy else None,
            "source_talent_points": self.source_talent_points.to_dict() if self.source_talent_points else None,
            "source_skill_points": self.source_skill_points.to_dict() if self.source_skill_points else None,
            "source_eq_quality": self.source_eq_quality.to_dict() if self.source_eq_quality else None,
            "source_user_worth": asdict(self.source_user_worth) if self.source_user_worth else None,
            "source_user_result_my": asdict(self.source_user_result_my) if self.source_user_result_my else None,
            "source_user_result_news": asdict(self.source_user_result_news) if self.source_user_result_news else None,
        }


def _source(endpoint: str, evidence: str, *, build: str | None = None, locale: str | None = None,
            captured_at: str | None = None, source_note: str = "") -> ProfileSourceRef:
    # build/locale/captured_at are only populated when explicitly provided by caller.
    return ProfileSourceRef(endpoint=endpoint, evidence=evidence, build=build, locale=locale,
                            captured_at=captured_at, source_note=source_note)


def _has_path(obj: Any, path: str) -> tuple[bool, Any]:
    """Return (present, value) for dot path over dict/object attrs. No guessing."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, Mapping):
            if part not in cur:
                return False, None
            cur = cur[part]
        else:
            if not hasattr(cur, part):
                return False, None
            cur = getattr(cur, part)
    return True, cur


def _observe(source: ProfileSourceRef, obj: Any, path: str, *, unknown: bool = False, note: str = "") -> ProfileFieldProvenance:
    present, value = _has_path(obj, path)
    if not present:
        state = ProfileValueState.MISSING
    elif value is None:
        state = ProfileValueState.NULL
    elif unknown:
        state = ProfileValueState.UNKNOWN
    else:
        state = ProfileValueState.PRESENT
    return ProfileFieldProvenance(source=source, path=path, present=present, value_state=state, note=note)


def _candidate(source: ProfileSourceRef, path: str, value: Any, state: ProfileValueState, *, present: bool, note: str = "") -> dict[str, Any]:
    return {
        "source": source.to_dict(),
        "path": path,
        "present": present,
        "value": value,
        "state": state.value,
        "note": note,
    }


def _integrate_scalar(field: str, observations: list[tuple[ProfileSourceRef, Any, str, bool, str]]) -> IntegratedField:
    """Integrate scalar-like observations.

    observations: (source, root_obj, path, treat_as_unknown, note)
    """
    candidates: list[dict[str, Any]] = []
    present_values: list[tuple[dict[str, Any], Any, ProfileFieldProvenance]] = []
    notes: list[str] = []
    saw_null = False
    saw_missing = False
    for source, root, path, treat_unknown, note in observations:
        prov = _observe(source, root, path, unknown=treat_unknown, note=note)
        present, value = _has_path(root, path)
        cand = _candidate(source, path, value if present else None, prov.value_state, present=present, note=note)
        candidates.append(cand)
        if not present:
            saw_missing = True
            continue
        if value is None:
            saw_null = True
            present_values.append((cand, None, prov))
            continue
        if treat_unknown:
            present_values.append((cand, value, prov))
            continue
        present_values.append((cand, value, prov))
    if not present_values:
        return IntegratedField(field=field, state=ProfileValueState.MISSING, candidates=tuple(candidates), notes=tuple(notes))

    # Check for unknown semantics
    if any(c[2].value_state == ProfileValueState.UNKNOWN for c in present_values):
        # keep as unknown but preserve candidates; do not claim merged value
        return IntegratedField(field=field, state=ProfileValueState.UNKNOWN, value=None, candidates=tuple(candidates), notes=tuple(notes))

    # All null
    non_missing = [(c, v, p) for c, v, p in present_values]
    if all(v is None for _, v, _ in non_missing):
        return IntegratedField(field=field, state=ProfileValueState.NULL, value=None, candidates=tuple(candidates), notes=tuple(notes))

    # Compare non-null concrete values
    concrete = [(c, v, p) for c, v, p in non_missing if v is not None]
    if not concrete:
        return IntegratedField(field=field, state=ProfileValueState.NULL, value=None, candidates=tuple(candidates), notes=tuple(notes))

    first_val = concrete[0][1]
    all_equal = all(v == first_val for _, v, _ in concrete)
    # null+value is a conflict (different states/meaning), keep explicit
    has_null_and_value = any(v is None for _, v, _ in non_missing) and bool(concrete)
    if all_equal and not has_null_and_value:
        return IntegratedField(
            field=field,
            state=ProfileValueState.PRESENT,
            value=first_val,
            candidates=tuple(candidates),
            chosen_from=concrete[0][2],
            notes=tuple(notes),
        )

    conflict = ProfileConflict(
        field=field,
        candidates=tuple(c for c, _, _ in non_missing),
        reason="different values/states across sources; no canonical source selected",
    )
    return IntegratedField(
        field=field,
        state=ProfileValueState.CONFLICT,
        value=None,
        candidates=tuple(candidates),
        conflicts=(conflict,),
        notes=tuple(notes),
    )


def _count_state(value: Any) -> ProfileValueState:
    if value is None:
        return ProfileValueState.NULL
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return ProfileValueState.PRESENT
    return ProfileValueState.UNKNOWN


def _iter_id_count_entries(raw: Any) -> list[tuple[Any, Any, str]]:
    """Best-effort extraction of (id, count, path_suffix) without guessing semantics.

    Supports observed/static-derived shapes:
    - dict/map: {id: count}
    - list: [{"itemId"/"id"/"itemType": ..., "count"/"amount"/"qty": ...}, ...] or scalar IDs
    Any unrecognized shape is returned as a single unknown entry by caller.
    """
    out: list[tuple[Any, Any, str]] = []
    if isinstance(raw, Mapping):
        for k, v in raw.items():
            out.append((k, v, f"[{k!r}]"))
        return out
    if isinstance(raw, list):
        for idx, item in enumerate(raw):
            if isinstance(item, Mapping):
                item_id = None
                for key in ("id", "itemId", "itemType", "type", "gemType", "tokenId"):
                    if key in item:
                        item_id = item.get(key)
                        break
                count = None
                count_key = None
                for key in ("count", "amount", "qty", "quantity", "value"):
                    if key in item:
                        count = item.get(key)
                        count_key = key
                        break
                if item_id is not None:
                    out.append((item_id, count, f"[{idx}]"))
                else:
                    out.append((item, None, f"[{idx}]"))
            else:
                out.append((item, None, f"[{idx}]"))
        return out
    return out


def _resolve_metadata_safe(
    raw_id: Any,
    *,
    category: str | None,
    catalog: MetadataCatalog | None,
    build: str | None,
    locale: str | None,
) -> InventoryMetadataResolution | None:
    # Only attempt for scalar IDs; preserve unknown structures.
    if raw_id is None or isinstance(raw_id, (dict, list, tuple, set)):
        return None
    try:
        meta = resolve_inventory_metadata(raw_id, category=category, catalog=catalog, build=build, locale=locale)
        # Conservative for generic inventory maps: encoded-equipment-range IDs are ambiguous
        # without endpoint/field context proving they are equipment itemType values.
        if category is None and meta.category == "equipment_item_type":
            return InventoryMetadataResolution(
                input_id=meta.input_id,
                category=meta.category,
                display_name=None,
                build=meta.build,
                locale=meta.locale,
                source={**dict(meta.source), "integration_note": "generic context; equipment itemType candidate not auto-resolved"},
                provenance=meta.provenance,
                evidence_level=meta.evidence_level,
                confidence="",
                resolution_status=MetadataResolutionStatus.AMBIGUOUS_MAPPING,
                localization_key="",
                notes=(meta.notes + "; " if meta.notes else "") + "Ambiguous in generic inventory context: could be encoded equipment itemType, but context not proven.",
                record=None,
                candidates=meta.candidates,
            )
        return meta
    except Exception as exc:  # pragma: no cover - defensive
        return InventoryMetadataResolution(
            input_id=str(raw_id),
            category=str(category or "unknown"),
            build=str(build or (catalog.provenance.build if catalog else "")),
            locale=str(locale or (catalog.provenance.locale if catalog else "")),
            source={"error": type(exc).__name__},
            provenance=catalog.provenance if catalog else None,
            resolution_status=MetadataResolutionStatus.UNRESOLVED,
            notes=f"Metadata resolution failed safely: {type(exc).__name__}",
        )


def _collect_items(
    *,
    raw: Any,
    source: ProfileSourceRef,
    base_path: str,
    category: str | None,
    catalog: MetadataCatalog | None,
    build: str | None,
    locale: str | None,
    resolve_metadata: bool,
) -> tuple[list[IntegratedInventoryItem], list[dict[str, Any]]]:
    items: list[IntegratedInventoryItem] = []
    unresolved: list[dict[str, Any]] = []
    if raw is None:
        return items, unresolved

    entries = _iter_id_count_entries(raw)
    if not entries and not isinstance(raw, (Mapping, list)):
        # unknown scalar/blob
        unresolved.append({
            "source": source.to_dict(),
            "path": base_path,
            "raw_id": raw,
            "reason": "unrecognized_inventory_shape",
        })
        return items, unresolved

    for raw_id, count, suffix in entries:
        item_path = f"{base_path}{suffix}"
        meta = _resolve_metadata_safe(raw_id, category=category, catalog=catalog, build=build, locale=locale) if resolve_metadata else None
        item = IntegratedInventoryItem(
            raw_id=raw_id,
            source=source,
            path=item_path,
            count=count,
            count_state=_count_state(count),
            metadata=meta,
            raw=raw_id,
        )
        items.append(item)
        if resolve_metadata and (meta is None or meta.display_name is None):
            unresolved.append({
                "source": source.to_dict(),
                "path": item_path,
                "raw_id": raw_id,
                "category": category,
                "resolution_status": meta.resolution_status.value if meta else "unresolved",
                "note": (meta.notes if meta else "metadata not resolved"),
            })
    return items, unresolved


def _collect_equipment_slots(
    *,
    raw: Any,
    source: ProfileSourceRef,
    base_path: str,
    catalog: MetadataCatalog | None,
    build: str | None,
    locale: str | None,
    resolve_metadata: bool,
) -> tuple[list[IntegratedEquipmentSlot], list[dict[str, Any]], list[dict[str, Any]]]:
    slots: list[IntegratedEquipmentSlot] = []
    unresolved: list[dict[str, Any]] = []
    unknowns: list[dict[str, Any]] = []
    if raw is None:
        return slots, unresolved, unknowns

    entries: list[tuple[str, Any, str]] = []
    if isinstance(raw, Mapping):
        for k, v in raw.items():
            entries.append((str(k), v, f"{base_path}[{k!r}]"))
    elif isinstance(raw, list):
        for idx, v in enumerate(raw):
            slot_key = str(idx)
            if isinstance(v, Mapping) and "slot" in v:
                slot_key = str(v.get("slot"))
            entries.append((slot_key, v, f"{base_path}[{idx}]"))
    else:
        unknowns.append({"source": source.to_dict(), "path": base_path, "reason": "unrecognized_equipment_slots_shape"})
        return slots, unresolved, unknowns

    for slot_key, value, path in entries:
        raw_item = value
        if isinstance(value, Mapping):
            # observed hints only; never assume schema
            for key in ("itemType", "item_type", "eqItemType", "itemId", "item", "id"):
                if key in value:
                    raw_item = value.get(key)
                    break
        state = ProfileValueState.NULL if raw_item is None else ProfileValueState.UNKNOWN
        decoded = None
        meta = None
        if raw_item is not None and not isinstance(raw_item, (dict, list, tuple, set)):
            # Conservative: structural decode only when metadata resolution is enabled and
            # we have an explicit/provided catalog context. No default catalog loading when
            # resolve_metadata is disabled.
            if resolve_metadata:
                try:
                    decoded_obj = resolve_equipment_item_type(raw_item, catalog=catalog or load_profile_metadata_catalog())
                    decoded = decoded_obj.to_dict()
                except Exception:
                    decoded = None
                meta = _resolve_metadata_safe(raw_item, category="equipment_item_type", catalog=catalog, build=build, locale=locale)
                if meta and meta.display_name:
                    state = ProfileValueState.PRESENT
                elif meta and meta.resolution_status in {MetadataResolutionStatus.UNRESOLVED, MetadataResolutionStatus.UNKNOWN_CATEGORY, MetadataResolutionStatus.AMBIGUOUS_MAPPING, MetadataResolutionStatus.UNSUPPORTED_BUILD, MetadataResolutionStatus.LOCALE_UNAVAILABLE}:
                    state = ProfileValueState.UNRESOLVED
                else:
                    state = ProfileValueState.UNKNOWN
                if meta is None or meta.display_name is None:
                    unresolved.append({
                        "source": source.to_dict(),
                        "path": path,
                        "slot": slot_key,
                        "raw_item": raw_item,
                        "resolution_status": meta.resolution_status.value if meta else "unresolved",
                        "note": (meta.notes if meta else "equipment metadata not resolved"),
                    })
                # Do not leak catalog labels when build/locale was explicitly requested but unsupported.
                if decoded is not None and isinstance(decoded, dict) and meta is not None and meta.resolution_status in {MetadataResolutionStatus.UNSUPPORTED_BUILD, MetadataResolutionStatus.LOCALE_UNAVAILABLE}:
                    decoded = {
                        **decoded,
                        "type_name": None,
                        "rarity_name": None,
                        "gem_name": None,
                        "rarity_type_name": None,
                        "unresolved_reason": (str(decoded.get("unresolved_reason") or "") + "; " if decoded.get("unresolved_reason") else "") + meta.notes,
                    }
            else:
                # Metadata resolution disabled: preserve raw item only; no decode/name attachment.
                state = ProfileValueState.UNKNOWN
        else:
            if isinstance(raw_item, (dict, list, tuple, set)):
                unknowns.append({"source": source.to_dict(), "path": path, "slot": slot_key, "reason": "unverified_nested_equipment_item_structure"})

        slots.append(IntegratedEquipmentSlot(
            slot_key=slot_key,
            source=source,
            path=path,
            raw_item=raw_item,
            item_state=state,
            decoded_equipment=decoded,
            metadata=meta,
        ))
    return slots, unresolved, unknowns


def integrate_profile_data(
    *,
    detail: PlayerProfile | None = None,
    info: UserProfileSummary | None = None,
    items: UserItemsInventory | None = None,
    equipment: EquipmentSnapshot | None = None,
    talents: TalentsSnapshot | None = None,
    custom_talents: CustomTalentsSnapshot | None = None,
    custom_talent_detail: CustomTalentDetail | None = None,
    mercy: MercySystemSnapshot | None = None,
    talent_points: TalentPointsTableSnapshot | None = None,
    skill_points: SkillPointsTable | None = None,
    equipment_quality: EquipmentQualityInfo | None = None,
    user_worth: TablePage | None = None,
    user_result_my: TablePage | None = None,
    user_result_news: TablePage | None = None,
    build: str | None = None,
    locale: str | None = None,
    catalog: MetadataCatalog | None = None,
    resolve_metadata: bool = True,
    source_build: str | None = None,
    source_locale: str | None = None,
    source_captured_at: str | None = None,
) -> IntegratedProfile:
    """Integrate existing profile-related snapshots into a provenance-preserving view.

    Pure function: no network, no RPC, no mutation of inputs. Partial input is allowed.
    ``build``/``locale`` are passed to metadata resolution only when explicitly provided.
    ``source_build``/``source_locale``/``source_captured_at`` label source provenance only when explicitly provided.
    """
    cat = catalog or (load_profile_metadata_catalog() if resolve_metadata else None)
    resolve_build = build if build is not None else source_build
    resolve_locale = locale if locale is not None else source_locale

    sources: list[ProfileSourceRef] = []
    fields: dict[str, IntegratedField] = {}
    conflicts: list[ProfileConflict] = []
    unresolved: list[dict[str, Any]] = []
    unknowns: list[dict[str, Any]] = []

    def add_source(endpoint: str, evidence: str, present: bool, note: str = "") -> ProfileSourceRef | None:
        if not present:
            return None
        src = _source(
            endpoint,
            evidence,
            build=source_build,
            locale=source_locale,
            captured_at=source_captured_at,
            source_note=note,
        )
        sources.append(src)
        return src

    detail_src = add_source("GetUserDetailDataWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, detail is not None, "PlayerProfile snapshot")
    info_src = add_source("GetUserInfoWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, info is not None, "UserProfileSummary snapshot")
    items_src = add_source("GetUserItemsWS", EVIDENCE_STATIC_DERIVED, items is not None, "UserItemsInventory snapshot (schema static-derived)")
    eq_src = add_source("GetEquipmentDataWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, equipment is not None, "EquipmentSnapshot top-level names runtime-response-verified; internals unverified")
    talents_src = add_source("GetTalentsDataWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, talents is not None, "TalentsSnapshot response runtime-response-verified; field map unverified")
    ct_src = add_source("GetCustomTalentsDataWS", EVIDENCE_STATIC_DERIVED, custom_talents is not None, "CustomTalentsSnapshot static-derived")
    ctd_src = add_source("GetCustomTalentDetailDataWS", EVIDENCE_STATIC_DERIVED, custom_talent_detail is not None, "CustomTalentDetail static-derived")
    mercy_src = add_source("GetMercySystemWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, mercy is not None, "MercySystemSnapshot mercySystem top-level runtime-response-verified")
    tp_src = add_source("GetTalentPointsTableWS", EVIDENCE_RUNTIME_RESPONSE_VERIFIED, talent_points is not None, "TalentPointsTableSnapshot expToTp top-level runtime-response-verified")
    sp_src = add_source("GetSkillPointsTableWS", EVIDENCE_STATIC_DERIVED, skill_points is not None, "SkillPointsTable static-callsite observed")
    eq_quality_src = add_source("GetEqQualityWS", EVIDENCE_STATIC_DERIVED, equipment_quality is not None, "EquipmentQualityInfo static-derived")
    worth_src = add_source("FetchUserWorthTableWS", EVIDENCE_STATIC_DERIVED, user_worth is not None, "TablePage static-derived")
    my_res_src = add_source("FetchUserResultMyTableWS", EVIDENCE_STATIC_DERIVED, user_result_my is not None, "TablePage static-derived")
    news_src = add_source("FetchUserResultNewsTableWS", EVIDENCE_STATIC_DERIVED, user_result_news is not None, "TablePage static-derived")

    # Identity / profile fields with explicit provenance/conflict handling.
    scalar_specs: list[tuple[str, list[tuple[ProfileSourceRef | None, Any, str, bool, str]]]] = [
        ("user_id", [(detail_src, detail, "id", False, ""), (info_src, info, "id", False, ""), (items_src, items, "user_id", False, "")]),
        ("username", [(detail_src, detail, "username", False, ""), (info_src, info, "username", False, "")]),
        ("country", [(detail_src, detail, "country", False, ""), (info_src, info, "country", False, "")]),
        ("info", [(detail_src, detail, "info", False, "")]),
        ("online", [(detail_src, detail, "online", False, "")]),
        ("from_mobile", [(detail_src, detail, "from_mobile", False, "")]),
        ("elite_at", [(detail_src, detail, "elite_at", False, "")]),
        ("deleted_by", [(detail_src, detail, "deleted_by", False, "")]),
        ("all_talent_points", [(detail_src, detail, "all_talent_points", False, "")]),
        ("popup_rand_id", [(detail_src, detail, "popup_rand_id", False, "")]),
        ("items.user_coins", [(items_src, items, "user_coins", False, "")]),
        ("equipment.elite_added", [(eq_src, equipment, "elite_added", False, "")]),
        ("custom_talents.max_slots", [(ct_src, custom_talents, "max_slots", False, "")]),
        ("custom_talents.est_price", [(ct_src, custom_talents, "est_price", False, "")]),
        ("custom_talent_detail.in_use", [(ctd_src, custom_talent_detail, "in_use", False, "")]),
        ("custom_talent_detail.est_price", [(ctd_src, custom_talent_detail, "est_price", False, "")]),
        ("talent_points.exp_to_tp", [(tp_src, talent_points, "exp_to_tp", False, "runtime-response-verified top-level field name only; structure unverified")]),
        ("mercy_system.mercy_system", [(mercy_src, mercy, "mercy_system", False, "runtime-response-verified top-level field name only; structure unverified")]),
        ("skill_points.skill_type", [(sp_src, skill_points, "skill_type", False, "")]),
        ("equipment_quality.eq_quality", [(eq_quality_src, equipment_quality, "eq_quality", True, "schema/semantics static-derived/unverified")]),
    ]
    for field_name, specs in scalar_specs:
        observations = [(src, obj, path, unknown, note) for src, obj, path, unknown, note in specs if src is not None and obj is not None]
        if not observations:
            continue
        merged = _integrate_scalar(field_name, observations)
        fields[field_name] = merged
        conflicts.extend(merged.conflicts)

    # Preserve opaque/raw structures as unknown/present snapshots (no semantic merge).
    opaque_specs: list[tuple[str, ProfileSourceRef | None, Any, str, str]] = [
        ("detail.user_stat", detail_src, detail, "user_stat", "nested schema not fully verified"),
        ("detail.season_user_stat", detail_src, detail, "season_user_stat", "nested schema not fully verified"),
        ("detail.tokens_used", detail_src, detail, "tokens_used", "structure unverified"),
        ("detail.time_results", detail_src, detail, "time_results", "structure unverified"),
        ("detail.eff_results", detail_src, detail, "eff_results", "structure unverified"),
        ("detail.arena_results", detail_src, detail, "arena_results", "structure unverified"),
        ("detail.no_user_stat_exp", detail_src, detail, "no_user_stat_exp", "semantics unverified"),
        ("detail.custom_talent_data", detail_src, detail, "custom_talent_data", "structure unverified"),
        ("items.items", items_src, items, "items", "inventory item map/list schema unverified"),
        ("items.eq", items_src, items, "eq", "equipped item structure unverified"),
        ("items.tokens_used", items_src, items, "tokens_used", "structure unverified"),
        ("items.ct", items_src, items, "ct", "custom talent inventory structure unverified"),
        ("items.custom_talent_data", items_src, items, "custom_talent_data", "structure unverified"),
        ("equipment.user_stat", eq_src, equipment, "user_stat", "nested structure unverified"),
        ("equipment.available_eq_items", eq_src, equipment, "available_eq_items", "nested structure unverified"),
        ("equipment.slots", eq_src, equipment, "slots", "nested structure unverified"),
        ("equipment.refreshment", eq_src, equipment, "refreshment", "nested structure unverified"),
        ("equipment.actual_boosts", eq_src, equipment, "actual_boosts", "nested structure unverified"),
        ("equipment.bonuses", eq_src, equipment, "bonuses", "nested structure unverified"),
        ("talents.data", talents_src, talents, "data", "field map unverified; preserved as raw dict"),
        ("custom_talents.user_items", ct_src, custom_talents, "user_items", "structure unverified"),
        ("custom_talents.user_ct", ct_src, custom_talents, "user_ct", "structure unverified"),
        ("custom_talents.custom_talent_data", ct_src, custom_talents, "custom_talent_data", "structure unverified"),
        ("custom_talents.sales", ct_src, custom_talents, "sales", "structure unverified"),
        ("custom_talents.user", ct_src, custom_talents, "user", "structure unverified"),
        ("custom_talent_detail.talent", ctd_src, custom_talent_detail, "talent", "structure unverified"),
        ("custom_talent_detail.logs", ctd_src, custom_talent_detail, "logs", "structure unverified"),
        ("custom_talent_detail.user_data", ctd_src, custom_talent_detail, "user_data", "structure unverified"),
        ("custom_talent_detail.trade", ctd_src, custom_talent_detail, "trade", "structure unverified"),
        ("skill_points.result", sp_src, skill_points, "result", "structure unverified"),
        ("user_worth.page", worth_src, user_worth, "rows", "table row schema unverified"),
        ("user_result_my.page", my_res_src, user_result_my, "rows", "table row schema unverified"),
        ("user_result_news.page", news_src, user_result_news, "rows", "table row schema unverified"),
    ]
    for field_name, src, obj, path, note in opaque_specs:
        if src is None or obj is None:
            continue
        prov = _observe(src, obj, path, unknown=False, note=note)
        present, value = _has_path(obj, path)
        # Opaque structures: present/non-null => UNKNOWN (schema not fully verified) but keep value as candidate.
        # null/missing remain explicit.
        if not present:
            state = ProfileValueState.MISSING
        elif value is None:
            state = ProfileValueState.NULL
        else:
            state = ProfileValueState.UNKNOWN
        fields[field_name] = IntegratedField(
            field=field_name,
            state=state,
            value=None,
            candidates=(_candidate(src, path, value if present else None, state, present=present, note=note),),
            chosen_from=prov,
            notes=(note,) if note else (),
        )
        if state == ProfileValueState.UNKNOWN:
            unknowns.append({"field": field_name, "source": src.to_dict(), "path": path, "reason": note})

    # Inventory/equipment references (best-effort, raw-preserving).
    inventory_items: list[IntegratedInventoryItem] = []
    equipment_slots: list[IntegratedEquipmentSlot] = []
    available_equipment: list[IntegratedInventoryItem] = []
    if items_src and items is not None:
        its, unr = _collect_items(raw=items.items, source=items_src, base_path="items.items", category=None, catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        inventory_items.extend(its)
        unresolved.extend(unr)
        # tokens used structure is unverified; preserve IDs but do not force token category.
        toks, unr2 = _collect_items(raw=items.tokens_used, source=items_src, base_path="items.tokens_used", category=None, catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        inventory_items.extend(toks)
        unresolved.extend(unr2)
        # GetUserItemsWS.eq shape is unverified; attempt slot-like extraction conservatively.
        eq_slots, unr_eq, unk_eq = _collect_equipment_slots(raw=items.eq, source=items_src, base_path="items.eq", catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        equipment_slots.extend(eq_slots)
        unresolved.extend(unr_eq)
        unknowns.extend(unk_eq)
    if eq_src and equipment is not None:
        slots, unr, unk = _collect_equipment_slots(raw=equipment.slots, source=eq_src, base_path="equipment.slots", catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        equipment_slots.extend(slots)
        unresolved.extend(unr)
        unknowns.extend(unk)
        # available_eq_items observed as map itemType->count
        avail, unr2 = _collect_items(raw=equipment.available_eq_items, source=eq_src, base_path="equipment.available_eq_items", category="equipment_item_type", catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        available_equipment.extend(avail)
        unresolved.extend(unr2)
        # actual boosts keys often encoded equipment itemType
        boosts, unr3 = _collect_items(raw=equipment.actual_boosts, source=eq_src, base_path="equipment.actual_boosts", category="equipment_item_type", catalog=cat, build=resolve_build, locale=resolve_locale, resolve_metadata=resolve_metadata)
        available_equipment.extend(boosts)
        unresolved.extend(unr3)

    # Dedup unresolved entries deterministically while preserving first-seen order.
    seen_unr: set[str] = set()
    dedup_unr: list[dict[str, Any]] = []
    for u in unresolved:
        key = repr((u.get("source", {}).get("endpoint"), u.get("path"), u.get("raw_id"), u.get("category"), u.get("slot")))
        if key in seen_unr:
            continue
        seen_unr.add(key)
        dedup_unr.append(u)

    return IntegratedProfile(
        sources=tuple(sources),
        fields=fields,
        inventory_items=tuple(inventory_items),
        equipment_slots=tuple(equipment_slots),
        available_equipment=tuple(available_equipment),
        conflicts=tuple(conflicts),
        unresolved=tuple(dedup_unr),
        unknowns=tuple(unknowns),
        source_detail=detail,
        source_info=info,
        source_items=items,
        source_equipment=equipment,
        source_talents=talents,
        source_custom_talents=custom_talents,
        source_custom_talent_detail=custom_talent_detail,
        source_mercy=mercy,
        source_talent_points=talent_points,
        source_skill_points=skill_points,
        source_eq_quality=equipment_quality,
        source_user_worth=user_worth,
        source_user_result_my=user_result_my,
        source_user_result_news=user_result_news,
    )


__all__ = [
    "EVIDENCE_RUNTIME_RESPONSE_VERIFIED",
    "EVIDENCE_STATIC_DERIVED",
    "EVIDENCE_STATIC_OBSERVED",
    "EVIDENCE_UNKNOWN",
    "IntegratedEquipmentSlot",
    "IntegratedField",
    "IntegratedInventoryItem",
    "IntegratedProfile",
    "ProfileConflict",
    "ProfileFieldProvenance",
    "ProfileSourceRef",
    "ProfileValueState",
    "integrate_profile_data",
]
