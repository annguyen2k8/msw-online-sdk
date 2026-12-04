"""M17 runtime/profile schema verification tests (local/offline only).

No network/login/account access. Uses synthetic fixtures and local protocol evidence only.
Synthetic fixtures are explicitly marked and must not be treated as runtime verification.
"""

import json
from pathlib import Path

import pytest

from minesweeper_sdk.evidence_pipeline import (
    build_contract_from_protocol_controller,
    build_profile_schema_inventory,
    build_schema_contract_from_fixture,
    compare_schema_contracts,
    import_fixture_json,
    observe_payload_schema,
)


def _fixture(endpoint: str, payload: dict, *, classification="runtime_candidate", build="1064", fixture_id=None):
    return {
        "fixture_id": fixture_id or f"{endpoint}-{build}",
        "endpoint": endpoint,
        "build": build,
        "classification": classification,
        "provenance": {
            "source": "manual_redacted_capture",
            "captured_at": "2026-12-01T10:00:00Z",
            "notes": "synthetic test payload; not runtime evidence",
        },
        "redaction": {"redacted": True},
        "payload": payload,
    }


def _import(endpoint: str, payload: dict, **kw):
    imported, report = import_fixture_json(json.dumps(_fixture(endpoint, payload, **kw)))
    return imported, report


def test_runtime_candidate_fixture_builds_schema_contract_with_provenance() -> None:
    imported, report = _import(
        "GetUserItemsWS",
        {"userId": 1, "items": {"550": 2}, "eq": {"0": "550"}, "tokensUsed": None},
        build="1064",
    )
    assert report.status.value == "runtime_candidate"  # pipeline does not auto-verify
    contract = build_schema_contract_from_fixture(imported, evidence_ref="fixture://local/redacted")
    d = contract.to_dict()
    assert d["endpoint"] == "GetUserItemsWS"
    assert d["build"] == "1064"
    assert d["classification"] == "runtime_candidate"
    assert d["verification_status"] == "runtime_candidate"
    assert d["evidence_ref"] == "fixture://local/redacted"
    paths = {f["field_path"] for f in d["fields"]}
    assert "payload.userId" in paths
    assert "payload.items" in paths
    assert "payload.items.*" in paths  # dynamic key map
    assert "payload.tokensUsed" in paths
    # null vs present distinction
    tokens = [f for f in d["fields"] if f["field_path"] == "payload.tokensUsed"][0]
    assert tokens["presence"] == "null"
    assert tokens["nullable"] is True


def test_static_only_protocol_contract_is_not_runtime_verified() -> None:
    contract = build_contract_from_protocol_controller("GetUserItemsWS")
    assert contract is not None
    assert contract.classification in {"static_observed", "runtime_observed_metadata"}
    assert contract.verification_status != "runtime_verified"
    summary = {f.field_path: f for f in contract.fields}
    assert "payload.userId" in summary
    assert any("runtime_payload_fixture_missing" in u for u in contract.unresolved_fields)


def test_synthetic_fixture_cannot_be_treated_as_runtime_verified() -> None:
    imported, report = _import("GetEquipmentDataWS", {"slots": [], "bonuses": {}}, classification="synthetic")
    assert report.status.value == "synthetic"
    contract = build_schema_contract_from_fixture(imported)
    assert contract.classification == "synthetic"
    assert contract.verification_status == "synthetic"
    assert any("not runtime evidence" in a.lower() for a in contract.ambiguities)


def test_missing_provenance_marks_incomplete() -> None:
    raw = {
        "endpoint": "GetUserItemsWS",
        "build": "1064",
        "classification": "runtime_candidate",
        "payload": {"userId": 1},
        "redaction": {"redacted": True},
        # no provenance
    }
    imported, report = import_fixture_json(json.dumps(raw))
    assert imported.status.value == "incomplete"
    assert any(i.code in {"missing_provenance_source", "missing_capture_timestamp"} for i in imported.validation.issues)


def test_nested_structures_and_dynamic_keys_observed() -> None:
    payload = {
        "slots": [{"id": 0, "itemType": "550", "isLocked": False, "meta": {"x": 1}}],
        "availableEqItems": {"550": 2, "551": 1},
        "refreshment": {"refreshPrice": 10, "nested": {"a": None}},
    }
    contract = observe_payload_schema(
        payload,
        endpoint="GetEquipmentDataWS",
        build="1064",
        evidence_ref="fixture://nested",
        classification="runtime_candidate",
        verification_status="runtime_candidate",
    )
    paths = {f.field_path for f in contract.fields}
    assert "payload.slots" in paths
    assert "payload.slots[]" in paths
    assert "payload.slots[].id" in paths
    assert "payload.slots[].meta.x" in paths
    assert "payload.availableEqItems.*" in paths
    assert "payload.refreshment.nested.a" in paths
    nested_a = [f for f in contract.fields if f.field_path == "payload.refreshment.nested.a"][0]
    assert nested_a.presence == "null"


def test_schema_drift_added_removed_type_and_nullability() -> None:
    old, _ = _import("GetUserItemsWS", {"userId": 1, "items": {"1": 2}, "eq": {}}, build="1064", fixture_id="old")
    new, _ = _import(
        "GetUserItemsWS",
        {"userId": "1", "items": {"1": 2}, "eq": None, "newField": {"a": 1}},
        build="1065",
        fixture_id="new",
    )
    old_c = build_schema_contract_from_fixture(old)
    new_c = build_schema_contract_from_fixture(new)
    report = compare_schema_contracts(old_c, new_c)
    kinds = {(i.change_type, i.field_path) for i in report.items}
    assert ("type_changed", "payload.userId") in kinds
    assert ("added", "payload.newField") in kinds or any(i.change_type == "added" and i.field_path.startswith("payload.newField") for i in report.items)
    # eq changed from object to null -> type/structure/nullability related
    assert any(i.field_path == "payload.eq" for i in report.items)


def test_incomplete_fixture_does_not_create_false_positive_removal_claim() -> None:
    old, _ = _import("GetEquipmentDataWS", {"slots": [], "bonuses": {}, "eliteAdded": False}, build="1064")
    # incomplete/new fixture missing bonuses due to omission, not proven removal
    new, _ = _import("GetEquipmentDataWS", {"slots": []}, build="1065")
    report = compare_schema_contracts(build_schema_contract_from_fixture(old), build_schema_contract_from_fixture(new))
    removed = [i for i in report.items if i.change_type == "removed" and i.field_path == "payload.bonuses"]
    assert removed, "should report observed absence"
    assert removed[0].confidence == "low"
    assert any("incomplete" in n.lower() or "may be" in n.lower() for n in removed[0].notes)
    assert any("incomplete" in a.lower() or "confidence" in a.lower() for a in report.ambiguities)


def test_build_comparison_same_build_warns() -> None:
    a, _ = _import("GetEqQualityWS", {"eqQuality": {"1": "Common"}}, build="1064")
    b, _ = _import("GetEqQualityWS", {"eqQuality": {"1": "Common", "2": "Rare"}}, build="1064")
    report = compare_schema_contracts(build_schema_contract_from_fixture(a), build_schema_contract_from_fixture(b))
    assert any("same build" in a.lower() for a in report.ambiguities)


def test_protocol_inventory_marks_blocked_runtime_endpoints() -> None:
    inv = build_profile_schema_inventory()
    assert "GetUserItemsWS" in inv
    assert "GetEquipmentDataWS" in inv
    assert "GetCustomTalentsDataWS" in inv
    assert "GetCustomTalentDetailDataWS" in inv
    assert "GetEqQualityWS" in inv
    # endpoint with runtime-response-verified schema metadata in protocol but no stored runtime fixture payload in repo
    eq = inv["GetEquipmentDataWS"]
    assert eq["summary"]["classification"] == "runtime_observed_metadata"
    assert "runtime_payload_fixture_missing" in inv["GetEquipmentDataWS"]["contract"]["unresolved_fields"]
    # no fixture payload in repo means not runtime-verified as fixture contract
    items = inv["GetUserItemsWS"]
    assert items["contract"]["verification_status"] != "runtime_verified"


def test_existing_live_verified_capture_has_no_target_runtime_payloads() -> None:
    # Guardrail: repo has selective verification capture, but it does NOT contain
    # redacted runtime payload fixtures for the M17 target endpoints.
    root = Path(__file__).resolve().parents[2]
    raw = (root / "evidence/LIVE_VERIFIED/raw_capture_redacted.json").read_text(encoding="utf-8")
    selective = (root / "evidence/LIVE_VERIFIED/selective_verification_redacted.json").read_text(encoding="utf-8")
    for needle in ["GetUserItemsWS", "GetEquipmentDataWS", "GetCustomTalentsDataWS", "GetCustomTalentDetailDataWS", "GetEqQualityWS"]:
        assert needle not in raw
        assert needle not in selective
