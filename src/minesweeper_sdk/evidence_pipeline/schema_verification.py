"""Runtime/static schema verification for profile endpoint payloads.

This module inspects *user-supplied* fixtures/imported evidence and existing
repository protocol evidence metadata. It does NOT capture runtime data, does
NOT perform network/login/account access, and does NOT auto-promote evidence to
runtime-verified.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..config import _default_protocol_root
from ..models import SafetyClass
from ..schemas.loader import SchemaLoader
from .models import FixtureClassification, VerificationStatus

MAX_SCHEMA_NODES = 2000
MAX_SCHEMA_DEPTH = 8


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _join_path(base: str, token: str) -> str:
    if not base:
        return token
    if token.startswith("["):
        return f"{base}{token}"
    return f"{base}.{token}"


def _is_dynamic_key_map(value: dict[str, Any]) -> bool:
    # Heuristic: object whose keys look like IDs/indexes rather than a fixed schema.
    # Conservative: only mark dynamic when all keys are non-empty and mostly numeric-like.
    if not value:
        return False
    keys = [str(k) for k in value]
    if any(not k for k in keys):
        return False
    numeric_like = sum(1 for k in keys if k.isdigit() or (k.startswith("-") and k[1:].isdigit()))
    return numeric_like == len(keys)


@dataclass(frozen=True, slots=True)
class SchemaFieldContract:
    """Observed/declared field contract. This is evidence-bound, not a universal schema."""

    field_path: str
    observed_types: tuple[str, ...]
    required: bool | None  # True/False when evidence supports it; None = unknown
    optional: bool | None
    nullable: bool | None
    presence: str  # present|null|missing|unknown
    source_endpoint: str | None
    evidence_ref: str | None
    build: str | None
    verification_status: str
    classification: str
    notes: tuple[str, ...] = ()
    is_dynamic_key: bool = False
    is_array_item: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SchemaContract:
    """Schema contract for one endpoint observation/provenance source."""

    endpoint: str | None
    build: str | None
    fixture_id: str | None
    evidence_ref: str | None
    classification: str
    verification_status: str
    generated_at: str
    provenance: dict[str, Any]
    fields: tuple[SchemaFieldContract, ...]
    ambiguities: tuple[str, ...] = ()
    unresolved_fields: tuple[str, ...] = ()
    schema_version: int = 1
    non_claims: tuple[str, ...] = (
        "Schema contract reflects only inspected evidence, not a complete server contract.",
        "Template/synthetic fixtures are not runtime evidence.",
        "Missing fields may indicate absent data, omission, redaction, or unseen runtime variants.",
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "endpoint": self.endpoint,
            "build": self.build,
            "fixture_id": self.fixture_id,
            "evidence_ref": self.evidence_ref,
            "classification": self.classification,
            "verification_status": self.verification_status,
            "generated_at": self.generated_at,
            "provenance": dict(self.provenance),
            "fields": [f.to_dict() for f in self.fields],
            "ambiguities": list(self.ambiguities),
            "unresolved_fields": list(self.unresolved_fields),
            "non_claims": list(self.non_claims),
        }


@dataclass(frozen=True, slots=True)
class SchemaDriftItem:
    """A single drift/compatibility observation between two schema contracts."""

    change_type: str  # added|removed|type_changed|nullability_changed|structure_changed|presence_changed
    field_path: str
    old: dict[str, Any] | None
    new: dict[str, Any] | None
    confidence: str  # observed|low|unknown
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SchemaDriftReport:
    """Comparison report between two evidence-bound schema observations."""

    endpoint: str | None
    old_build: str | None
    new_build: str | None
    old_evidence_ref: str | None
    new_evidence_ref: str | None
    old_classification: str | None
    new_classification: str | None
    old_verification_status: str | None
    new_verification_status: str | None
    compared_at: str
    items: tuple[SchemaDriftItem, ...]
    ambiguities: tuple[str, ...] = ()
    non_claims: tuple[str, ...] = (
        "Drift is evidence-relative; missing fields can be caused by incomplete fixtures.",
        "No SDK model is auto-modified by drift detection.",
    )

    @property
    def has_changes(self) -> bool:
        return bool(self.items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "endpoint": self.endpoint,
            "old_build": self.old_build,
            "new_build": self.new_build,
            "old_evidence_ref": self.old_evidence_ref,
            "new_evidence_ref": self.new_evidence_ref,
            "old_classification": self.old_classification,
            "new_classification": self.new_classification,
            "old_verification_status": self.old_verification_status,
            "new_verification_status": self.new_verification_status,
            "compared_at": self.compared_at,
            "has_changes": self.has_changes,
            "items": [i.to_dict() for i in self.items],
            "ambiguities": list(self.ambiguities),
            "non_claims": list(self.non_claims),
        }


def _presence_for_value(value: Any) -> str:
    if value is None:
        return "null"
    return "present"


def _schema_nodes(
    value: Any,
    *,
    path: str,
    endpoint: str | None,
    build: str | None,
    evidence_ref: str | None,
    verification_status: str,
    classification: str,
    depth: int,
    max_depth: int,
    nodes: list[SchemaFieldContract],
    seen: set[str],
    dynamic_key_paths: set[str],
) -> None:
    if len(nodes) >= MAX_SCHEMA_NODES:
        return
    if depth > max_depth:
        if path and path not in seen:
            nodes.append(
                SchemaFieldContract(
                    field_path=path,
                    observed_types=(_json_type_name(value),),
                    required=None,
                    optional=None,
                    nullable=None,
                    presence=_presence_for_value(value),
                    source_endpoint=endpoint,
                    evidence_ref=evidence_ref,
                    build=build,
                    verification_status=verification_status,
                    classification=classification,
                    notes=("max_depth_reached; nested structure not fully expanded",),
                )
            )
            seen.add(path)
        return

    if isinstance(value, dict):
        if path and path not in seen:
            nodes.append(
                SchemaFieldContract(
                    field_path=path,
                    observed_types=("object",),
                    required=None,
                    optional=None,
                    nullable=False,
                    presence="present",
                    source_endpoint=endpoint,
                    evidence_ref=evidence_ref,
                    build=build,
                    verification_status=verification_status,
                    classification=classification,
                    notes=("object observed",),
                )
            )
            seen.add(path)

        dynamic = _is_dynamic_key_map(value)
        if dynamic:
            dynamic_key_paths.add(path or "$")
            # record a wildcard contract for dynamic-key values
            # inspect representative sample values by type shape.
            samples: dict[str, Any] = {}
            for v in value.values():
                t = _json_type_name(v)
                if t not in samples:
                    samples[t] = v
                # preserve one null and one non-null sample where possible
                if "null" in samples and len(samples) >= 2:
                    break
            wildcard = _join_path(path, "*") if path else "*"
            observed_types = tuple(sorted({_json_type_name(v) for v in value.values()})) or ("unknown",)
            nullable = any(v is None for v in value.values())
            nodes.append(
                SchemaFieldContract(
                    field_path=wildcard,
                    observed_types=observed_types,
                    required=None,
                    optional=None,
                    nullable=nullable,
                    presence="present",
                    source_endpoint=endpoint,
                    evidence_ref=evidence_ref,
                    build=build,
                    verification_status=verification_status,
                    classification=classification,
                    notes=("dynamic_key_map; keys are runtime/user-specific IDs or slot indexes",),
                    is_dynamic_key=True,
                )
            )
            seen.add(wildcard)
            for sample in samples.values():
                _schema_nodes(
                    sample,
                    path=wildcard,
                    endpoint=endpoint,
                    build=build,
                    evidence_ref=evidence_ref,
                    verification_status=verification_status,
                    classification=classification,
                    depth=depth + 1,
                    max_depth=max_depth,
                    nodes=nodes,
                    seen=seen,
                    dynamic_key_paths=dynamic_key_paths,
                )
            return

        for key, child in value.items():
            child_path = _join_path(path, str(key))
            if child_path not in seen:
                nodes.append(
                    SchemaFieldContract(
                        field_path=child_path,
                        observed_types=(_json_type_name(child),),
                        required=None,
                        optional=None,
                        nullable=(child is None),
                        presence=_presence_for_value(child),
                        source_endpoint=endpoint,
                        evidence_ref=evidence_ref,
                        build=build,
                        verification_status=verification_status,
                        classification=classification,
                        notes=("field observed in inspected payload",),
                    )
                )
                seen.add(child_path)
            if isinstance(child, (dict, list)):
                _schema_nodes(
                    child,
                    path=child_path,
                    endpoint=endpoint,
                    build=build,
                    evidence_ref=evidence_ref,
                    verification_status=verification_status,
                    classification=classification,
                    depth=depth + 1,
                    max_depth=max_depth,
                    nodes=nodes,
                    seen=seen,
                    dynamic_key_paths=dynamic_key_paths,
                )
        return

    if isinstance(value, list):
        if path and path not in seen:
            nodes.append(
                SchemaFieldContract(
                    field_path=path,
                    observed_types=("array",),
                    required=None,
                    optional=None,
                    nullable=False,
                    presence="present",
                    source_endpoint=endpoint,
                    evidence_ref=evidence_ref,
                    build=build,
                    verification_status=verification_status,
                    classification=classification,
                    notes=(f"array observed; length={len(value)}",),
                )
            )
            seen.add(path)
        if not value:
            return
        # Sample up to first few distinct-typed items.
        item_samples: list[Any] = []
        seen_types: set[str] = set()
        for item in value:
            t = _json_type_name(item)
            if t not in seen_types or len(item_samples) < 2:
                item_samples.append(item)
                seen_types.add(t)
            if len(seen_types) >= 3:
                break
        item_path = _join_path(path, "[]")
        observed_types = tuple(sorted({_json_type_name(i) for i in value}))
        nodes.append(
            SchemaFieldContract(
                field_path=item_path,
                observed_types=observed_types,
                required=None,
                optional=None,
                nullable=any(i is None for i in value),
                presence="present",
                source_endpoint=endpoint,
                evidence_ref=evidence_ref,
                build=build,
                verification_status=verification_status,
                classification=classification,
                notes=("array item sample",),
                is_array_item=True,
            )
        )
        seen.add(item_path)
        for sample in item_samples:
            _schema_nodes(
                sample,
                path=item_path,
                endpoint=endpoint,
                build=build,
                evidence_ref=evidence_ref,
                verification_status=verification_status,
                classification=classification,
                depth=depth + 1,
                max_depth=max_depth,
                nodes=nodes,
                seen=seen,
                dynamic_key_paths=dynamic_key_paths,
            )
        return

    # scalar root
    if path and path not in seen:
        nodes.append(
            SchemaFieldContract(
                field_path=path,
                observed_types=(_json_type_name(value),),
                required=None,
                optional=None,
                nullable=(value is None),
                presence=_presence_for_value(value),
                source_endpoint=endpoint,
                evidence_ref=evidence_ref,
                build=build,
                verification_status=verification_status,
                classification=classification,
                notes=("scalar observed",),
            )
        )
        seen.add(path)


def observe_payload_schema(
    payload: Any,
    *,
    endpoint: str | None,
    build: str | None = None,
    fixture_id: str | None = None,
    evidence_ref: str | None = None,
    classification: str = "unknown",
    verification_status: str = "unknown",
    max_depth: int = MAX_SCHEMA_DEPTH,
) -> SchemaContract:
    """Build a schema contract from an observed payload.

    The result is evidence-bound: required/optional are unknown unless stronger
    external evidence says otherwise. Missing-vs-null is only known for observed
    fields in this payload.
    """
    nodes: list[SchemaFieldContract] = []
    seen: set[str] = set()
    dynamic_key_paths: set[str] = set()
    _schema_nodes(
        payload,
        path="payload",
        endpoint=endpoint,
        build=build,
        evidence_ref=evidence_ref,
        verification_status=verification_status,
        classification=classification,
        depth=0,
        max_depth=max_depth,
        nodes=nodes,
        seen=seen,
        dynamic_key_paths=dynamic_key_paths,
    )

    ambiguities: list[str] = []
    unresolved: list[str] = []
    if classification in {FixtureClassification.TEMPLATE.value, FixtureClassification.SYNTHETIC.value}:
        ambiguities.append("Fixture is template/synthetic; field observations are not runtime evidence.")
    if verification_status not in {VerificationStatus.RUNTIME_VERIFIED.value}:
        unresolved.append("runtime_field_semantics_unverified")
    if not isinstance(payload, dict):
        ambiguities.append("Payload root is not an object; top-level contract is partial.")
    if dynamic_key_paths:
        ambiguities.append("Dynamic-key maps detected; keys may vary per user/build and are not fixed field names.")
    if len(nodes) >= MAX_SCHEMA_NODES:
        ambiguities.append("Schema observation truncated at MAX_SCHEMA_NODES; contract is incomplete.")

    provenance = {
        "endpoint": endpoint,
        "build": build,
        "fixture_id": fixture_id,
        "evidence_ref": evidence_ref,
        "classification": classification,
        "verification_status": verification_status,
        "observed_at": _utc_now_iso(),
        "observer": "minesweeper_sdk.evidence_pipeline.schema_verification",
    }
    return SchemaContract(
        endpoint=endpoint,
        build=build,
        fixture_id=fixture_id,
        evidence_ref=evidence_ref,
        classification=classification,
        verification_status=verification_status,
        generated_at=_utc_now_iso(),
        provenance=provenance,
        fields=tuple(nodes),
        ambiguities=tuple(ambiguities),
        unresolved_fields=tuple(dict.fromkeys(unresolved)),
    )


def build_schema_contract_from_fixture(imported: Any, *, evidence_ref: str | None = None) -> SchemaContract:
    """Build schema contract from an ImportedFixture-like object."""
    endpoint = getattr(imported, "endpoint", None)
    build = getattr(imported, "build", None)
    fixture_id = getattr(imported, "fixture_id", None)
    classification = getattr(getattr(imported, "classification", None), "value", None) or str(getattr(imported, "classification", "unknown"))
    status = getattr(getattr(imported, "status", None), "value", None) or str(getattr(imported, "status", "unknown"))
    payload = getattr(imported, "payload", None)
    provenance = dict(getattr(imported, "provenance", {}) or {})
    ref = evidence_ref or provenance.get("evidence_ref") or provenance.get("source") or f"fixture:{fixture_id}" 
    contract = observe_payload_schema(
        payload,
        endpoint=endpoint,
        build=build,
        fixture_id=fixture_id,
        evidence_ref=str(ref) if ref is not None else None,
        classification=classification,
        verification_status=status,
    )
    # merge fixture provenance
    merged = dict(contract.provenance)
    merged["fixture_provenance"] = provenance
    merged["redaction"] = getattr(getattr(imported, "redaction", None), "to_dict", dict)()
    merged["validation"] = getattr(getattr(imported, "validation", None), "to_dict", dict)()
    return SchemaContract(
        endpoint=contract.endpoint,
        build=contract.build,
        fixture_id=contract.fixture_id,
        evidence_ref=contract.evidence_ref,
        classification=contract.classification,
        verification_status=contract.verification_status,
        generated_at=contract.generated_at,
        provenance=merged,
        fields=contract.fields,
        ambiguities=contract.ambiguities,
        unresolved_fields=contract.unresolved_fields,
        non_claims=contract.non_claims,
    )


def _contract_field_map(contract: SchemaContract) -> dict[str, SchemaFieldContract]:
    return {f.field_path: f for f in contract.fields}


def compare_schema_contracts(
    old: SchemaContract,
    new: SchemaContract,
    *,
    allow_cross_endpoint: bool = False,
) -> SchemaDriftReport:
    """Compare two schema contracts and report evidence-relative drift.

    The comparison does not claim runtime truth when evidence is incomplete.
    """
    if not allow_cross_endpoint and old.endpoint != new.endpoint:
        raise ValueError(f"Cannot compare different endpoints: {old.endpoint!r} != {new.endpoint!r}")

    old_map = _contract_field_map(old)
    new_map = _contract_field_map(new)
    items: list[SchemaDriftItem] = []
    ambiguities: list[str] = []

    # Evidence quality affects confidence.
    # Conservative: only treat as high-confidence "observed" when both sides are runtime_verified.
    weak_old = old.verification_status != VerificationStatus.RUNTIME_VERIFIED.value
    weak_new = new.verification_status != VerificationStatus.RUNTIME_VERIFIED.value
    if old.classification in {FixtureClassification.TEMPLATE.value, FixtureClassification.SYNTHETIC.value} or new.classification in {FixtureClassification.TEMPLATE.value, FixtureClassification.SYNTHETIC.value}:
        ambiguities.append("One or both contracts are template/synthetic; drift confidence is limited and not runtime evidence.")
    if weak_old or weak_new:
        ambiguities.append("One or both contracts are not runtime_verified; drift confidence is low and changes need confirmation.")
    if old.build == new.build:
        ambiguities.append("Both contracts declare the same build; differences may be fixture incompleteness or capture variance.")

    all_paths = sorted(set(old_map) | set(new_map))
    for path in all_paths:
        o = old_map.get(path)
        n = new_map.get(path)
        if o is None and n is not None:
            # added or only-seen-in-new
            confidence = "low" if (weak_old or weak_new) else "observed"
            note = "Field present in new contract but absent in old contract."
            if weak_old:
                note += " Old evidence may be incomplete; do not treat as guaranteed server-side addition."
            items.append(
                SchemaDriftItem(
                    change_type="added",
                    field_path=path,
                    old=None,
                    new=n.to_dict(),
                    confidence=confidence,
                    notes=(note,),
                )
            )
            continue
        if o is not None and n is None:
            confidence = "low" if (weak_old or weak_new) else "observed"
            note = "Field present in old contract but absent in new contract."
            if weak_new:
                note += " New evidence may be incomplete; do not treat as guaranteed server-side removal."
            items.append(
                SchemaDriftItem(
                    change_type="removed",
                    field_path=path,
                    old=o.to_dict(),
                    new=None,
                    confidence=confidence,
                    notes=(note,),
                )
            )
            continue
        assert o is not None and n is not None

        if tuple(o.observed_types) != tuple(n.observed_types):
            items.append(
                SchemaDriftItem(
                    change_type="type_changed",
                    field_path=path,
                    old={"observed_types": list(o.observed_types), "presence": o.presence},
                    new={"observed_types": list(n.observed_types), "presence": n.presence},
                    confidence="low" if (weak_old or weak_new) else "observed",
                    notes=("Observed type set changed between evidence snapshots.",),
                )
            )

        # Nullability / missing-vs-null
        old_null = o.nullable
        new_null = n.nullable
        old_presence = o.presence
        new_presence = n.presence
        if old_presence != new_presence:
            # distinguish null vs missing where observed
            change_type = "nullability_changed" if ("null" in {old_presence, new_presence}) else "presence_changed"
            note = "Presence changed between observations."
            if {old_presence, new_presence} <= {"present", "null"}:
                note = "Field changed between null and non-null observed values."
            elif "missing" in {old_presence, new_presence}:
                note = "Field missing/present differs; may be optional field or incomplete fixture."
            items.append(
                SchemaDriftItem(
                    change_type=change_type,
                    field_path=path,
                    old={"presence": old_presence, "nullable": old_null},
                    new={"presence": new_presence, "nullable": new_null},
                    confidence="low" if (weak_old or weak_new) else "observed",
                    notes=(note,),
                )
            )
        elif old_null != new_null and (old_null is not None or new_null is not None):
            items.append(
                SchemaDriftItem(
                    change_type="nullability_changed",
                    field_path=path,
                    old={"nullable": old_null, "presence": old_presence},
                    new={"nullable": new_null, "presence": new_presence},
                    confidence="low" if (weak_old or weak_new) else "observed",
                    notes=("Nullability marker differs.",),
                )
            )

        # Structure change: object/list/scalar category shift.
        old_kind = _kind_from_types(o.observed_types)
        new_kind = _kind_from_types(n.observed_types)
        if old_kind != new_kind and old_kind != "unknown" and new_kind != "unknown":
            items.append(
                SchemaDriftItem(
                    change_type="structure_changed",
                    field_path=path,
                    old={"kind": old_kind, "observed_types": list(o.observed_types)},
                    new={"kind": new_kind, "observed_types": list(n.observed_types)},
                    confidence="low" if (weak_old or weak_new) else "observed",
                    notes=("Structural kind changed (object/array/scalar).",),
                )
            )

    # dedupe identical drift items (can happen from type+structure rules)
    deduped: list[SchemaDriftItem] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    for item in items:
        key = (item.change_type, item.field_path, json.dumps(item.old, sort_keys=True, ensure_ascii=False), json.dumps(item.new, sort_keys=True, ensure_ascii=False))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)

    return SchemaDriftReport(
        endpoint=new.endpoint or old.endpoint,
        old_build=old.build,
        new_build=new.build,
        old_evidence_ref=old.evidence_ref,
        new_evidence_ref=new.evidence_ref,
        old_classification=old.classification,
        new_classification=new.classification,
        old_verification_status=old.verification_status,
        new_verification_status=new.verification_status,
        compared_at=_utc_now_iso(),
        items=tuple(deduped),
        ambiguities=tuple(dict.fromkeys(ambiguities)),
    )


def _kind_from_types(types: tuple[str, ...] | list[str]) -> str:
    tset = set(types)
    tset.discard("null")
    if not tset:
        return "null" if "null" in set(types) else "unknown"
    if tset == {"object"}:
        return "object"
    if tset == {"array"}:
        return "array"
    if tset.issubset({"string", "integer", "number", "boolean"}):
        return "scalar"
    if "object" in tset or "array" in tset:
        return "mixed"
    return "scalar"


def save_schema_contract(contract: SchemaContract, path: str | Path, *, overwrite: bool = False) -> Path:
    target = Path(path).expanduser()
    if target.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(contract.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def load_schema_contract(path: str | Path) -> dict[str, Any]:
    target = Path(path).expanduser()
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Schema contract JSON must be an object")
    return data


def summarize_schema_contract(contract: SchemaContract) -> dict[str, Any]:
    """Small human/CI-friendly summary."""
    type_counts: dict[str, int] = {}
    dynamic_keys = 0
    nullable = 0
    for f in contract.fields:
        for t in f.observed_types:
            type_counts[t] = type_counts.get(t, 0) + 1
        if f.is_dynamic_key:
            dynamic_keys += 1
        if f.nullable:
            nullable += 1
    return {
        "endpoint": contract.endpoint,
        "build": contract.build,
        "fixture_id": contract.fixture_id,
        "classification": contract.classification,
        "verification_status": contract.verification_status,
        "field_count": len(contract.fields),
        "dynamic_key_fields": dynamic_keys,
        "nullable_fields": nullable,
        "observed_type_counts": type_counts,
        "ambiguities": list(contract.ambiguities),
        "unresolved_fields": list(contract.unresolved_fields),
    }


# ---- Known evidence helpers (repo-local, no network) -----------------------

_PROFILE_CONTROLLER_SPECS: dict[str, dict[str, Any]] = {
    "GetUserDetailDataWS": {
        "request": {"popupRandId": "string|null", "userId": "integer"},
        "response_fields": {
            "popupRandId": "string|null",
            "user": "object",
            "user.id": "integer",
            "user.username": "string|null",
            "user.country": "string|null",
            "user.info": "string|null",
            "user.deletedBy": "integer|null",
            "user.eliteAt": "string|null",
            "user.online": "boolean|null",
            "user.fromMobile": "boolean|null",
            "userStat": "object|null",
            "seasonUserStat": "object|null",
            "tokensUsed": "object|null",
            "timeResults": "unknown|null",
            "effResults": "unknown|null",
            "noUserStatExp": "unknown|null",
            "arenaResults": "unknown|null",
            "allTalentPoints": "number|null",
            "customTalentData": "unknown|null",
        },
    },
    "GetEquipmentDataWS": {
        "request": None,
        "response_fields": {
            "userStat": "object|null",
            "availableEqItems": "object|null",
            "slots": "array|null",
            "refreshment": "object|null",
            "actualBoosts": "object|null",
            "bonuses": "object|null",
            "eliteAdded": "boolean|null",
        },
    },
    "GetUserItemsWS": {
        "request": {"userId": "integer"},
        "response_fields": {
            "userId": "integer|null",
            "userCoins": "number|null",
            "items": "object|array|null",
            "eq": "object|array|null",
            "tokensUsed": "object|null",
            "ct": "object|array|null",
            "customTalentData": "object|array|null",
        },
    },
    "GetCustomTalentsDataWS": {
        "request": {"userId": "integer"},
        "response_fields": {
            "userItems": "object|array|null",
            "userCt": "object|array|null",
            "customTalentData": "object|array|null",
            "maxSlots": "number|null",
            "sales": "object|array|null",
            "user": "object|null",
            "estPrice": "number|null",
        },
    },
    "GetCustomTalentDetailDataWS": {
        "request": {"talentId": "integer"},
        "response_fields": {
            "talent": "object|null",
            "logs": "array|null",
            "userData": "object|null",
            "trade": "object|null",
            "estPrice": "number|null",
            "inUse": "boolean|null",
        },
    },
    "GetEqQualityWS": {
        "request": None,
        "response_fields": {
            "eqQuality": "object|array|null",
        },
    },
    "GetTalentsDataWS": {
        "request": None,
        "response_fields": {},
    },
    "GetMercySystemWS": {
        "request": None,
        "response_fields": {
            "mercySystem": "unknown|null",
        },
    },
    "GetTalentPointsTableWS": {
        "request": None,
        "response_fields": {
            "expToTp": "object|array|null",
        },
    },
    "GetSkillPointsTableWS": {
        "request": {"type": "string"},
        "response_fields": {
            "type": "string|null",
            "result": "object|array|null",
        },
    },
}


def _status_from_runtime_verification(runtime_status: str, *, has_field_map: bool) -> str:
    if runtime_status == "runtime-response-verified" and has_field_map:
        return "runtime_response_verified_partial"
    if runtime_status == "runtime-response-verified":
        return "runtime_response_verified_top_level_only"
    if runtime_status == "runtime-observed":
        return "runtime_observed_partial"
    return "static_only"


def build_contract_from_protocol_controller(
    controller_name: str,
    *,
    protocol_root: str | Path = "protocol/controllers",
    evidence_ref: str | None = None,
) -> SchemaContract | None:
    """Build a conservative schema contract from a local protocol controller JSON.

    Uses only local repository evidence. It never claims runtime fixture verification.
    """
    path = Path(protocol_root) / f"{controller_name}.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    endpoint = str(raw.get("controller") or controller_name)
    spec = _PROFILE_CONTROLLER_SPECS.get(endpoint, {})
    raw_runtime = raw.get("runtime_verification")
    runtime: dict[str, Any] = raw_runtime if isinstance(raw_runtime, dict) else {}
    raw_resp = raw.get("response_schema")
    resp: dict[str, Any] = raw_resp if isinstance(raw_resp, dict) else {}
    runtime_status = str(runtime.get("status") or "static-only")
    response_fields = spec.get("response_fields", {}) if isinstance(spec, dict) else {}
    # Prefer explicit protocol response_schema.fields when present.
    raw_schema_fields = resp.get("fields")
    schema_fields = raw_schema_fields if isinstance(raw_schema_fields, dict) else None
    if schema_fields:
        response_fields = {str(k): str(v) for k, v in schema_fields.items()}
    verification_status = _status_from_runtime_verification(runtime_status, has_field_map=bool(response_fields))
    classification = "static_observed"
    if runtime_status.startswith("runtime"):
        classification = "runtime_observed_metadata"

    fields: list[SchemaFieldContract] = []
    for field_path, type_desc in response_fields.items():
        # parse "a|b|null" descriptors
        parts = [p.strip() for p in str(type_desc).split("|") if p.strip()]
        nullable = any(p.lower() == "null" for p in parts)
        observed_types = tuple(p.lower() for p in parts if p.lower() != "null") or ("unknown",)
        fields.append(
            SchemaFieldContract(
                field_path=f"payload.{field_path}",
                observed_types=observed_types,
                required=None,
                optional=None,
                nullable=nullable,
                presence="unknown",
                source_endpoint=endpoint,
                evidence_ref=evidence_ref or str(path),
                build="1064",
                verification_status=verification_status,
                classification=classification,
                notes=("Derived from local protocol schema metadata; not a runtime fixture payload.",),
            )
        )

    ambiguities: list[str] = []
    unresolved: list[str] = ["runtime_payload_fixture_missing"]
    if not response_fields:
        ambiguities.append("No field-level response schema recorded; only top-level/runtime status evidence available.")
        unresolved.append("field_level_schema_unverified")
    if runtime_status != "runtime-response-verified":
        unresolved.append("runtime_response_not_verified")
    if runtime_status == "runtime-response-verified":
        ambiguities.append("Runtime-response-verified protocol metadata exists, but no redacted runtime fixture payload is stored in repo.")

    provenance = {
        "endpoint": endpoint,
        "build": "1064",
        "source": str(path),
        "runtime_verification": runtime,
        "response_schema": resp,
        "request_schema": raw.get("request_schema"),
        "observer": "build_contract_from_protocol_controller",
    }
    return SchemaContract(
        endpoint=endpoint,
        build="1064",
        fixture_id=None,
        evidence_ref=evidence_ref or str(path),
        classification=classification,
        verification_status=verification_status,
        generated_at=_utc_now_iso(),
        provenance=provenance,
        fields=tuple(fields),
        ambiguities=tuple(ambiguities),
        unresolved_fields=tuple(dict.fromkeys(unresolved)),
    )


def build_profile_schema_inventory(*, protocol_root: str | Path = "protocol/controllers") -> dict[str, dict[str, Any]]:
    """Build contracts for known profile endpoints from local protocol evidence.

    Returns mapping endpoint -> {contract, summary, evidence_status}. No network.
    """
    inventory: dict[str, dict[str, Any]] = {}
    for endpoint in _PROFILE_CONTROLLER_SPECS:
        contract = build_contract_from_protocol_controller(endpoint, protocol_root=protocol_root)
        if contract is None:
            inventory[endpoint] = {
                "endpoint": endpoint,
                "evidence_status": "missing_protocol_schema",
                "contract": None,
                "summary": None,
            }
            continue
        inventory[endpoint] = {
            "endpoint": endpoint,
            "evidence_status": contract.verification_status,
            "contract": contract.to_dict(),
            "summary": summarize_schema_contract(contract),
        }
    return inventory


def _resolve_protocol_paths(protocol_root: str | Path) -> tuple[Path, Path]:
    """Resolve (loader_root, controllers_dir) from either a parent dir or protocol/controllers."""
    candidate = Path(protocol_root)
    if (candidate / "protocol" / "controllers").is_dir():
        return candidate, candidate / "protocol" / "controllers"
    if candidate.name == "controllers" and candidate.parent.name == "protocol" and candidate.is_dir():
        return candidate.parent.parent, candidate
    if candidate.name == "protocol" and (candidate / "controllers").is_dir():
        return candidate.parent, candidate / "controllers"
    if str(protocol_root) == "protocol/controllers":
        default_root = _default_protocol_root()
        return default_root, default_root / "protocol" / "controllers"
    return candidate, candidate


def build_readonly_schema_inventory(*, protocol_root: str | Path = "protocol/controllers") -> dict[str, dict[str, Any]]:
    """Build offline schema contracts for all safe read-only controllers.

    Enumerates PublicReadOnly and SessionScoped controllers via SchemaLoader.
    Never performs network calls and never claims runtime_verified status.
    """
    loader_root, controllers_dir = _resolve_protocol_paths(protocol_root)
    controllers = SchemaLoader(loader_root).load_controllers()
    safe_tiers = {SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED}
    inventory: dict[str, dict[str, Any]] = {}
    for endpoint, meta in sorted(controllers.items()):
        if meta.safety_class not in safe_tiers:
            continue
        contract = build_contract_from_protocol_controller(endpoint, protocol_root=controllers_dir)
        if contract is None:
            inventory[endpoint] = {
                "endpoint": endpoint,
                "safety_class": meta.safety_class.value,
                "role": meta.role,
                "evidence_status": "missing_protocol_schema",
                "contract": None,
                "summary": None,
            }
            continue
        inventory[endpoint] = {
            "endpoint": endpoint,
            "safety_class": meta.safety_class.value,
            "role": meta.role,
            "evidence_status": contract.verification_status,
            "contract": contract.to_dict(),
            "summary": summarize_schema_contract(contract),
        }
    return inventory
