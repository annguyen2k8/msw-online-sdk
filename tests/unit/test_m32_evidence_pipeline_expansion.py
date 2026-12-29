"""M32 tests for read-only evidence pipeline expansion (offline only)."""

import json
from pathlib import Path

import pytest

from minesweeper_sdk.config import _default_protocol_root
from minesweeper_sdk.evidence_pipeline import (
    PROFILE_SUPPORTED_ENDPOINTS,
    SUPPORTED_ENDPOINTS,
    build_profile_schema_inventory,
    build_readonly_schema_inventory,
    build_schema_contract_from_fixture,
    import_fixture_json,
)
from minesweeper_sdk.models import SafetyClass
from minesweeper_sdk.schemas.loader import SchemaLoader

_NEW_READONLY_ENDPOINTS = (
    "GetEconomyDataWS",
    "GetWalletDataWS",
    "GetSessionsWS",
    "GetMarketPriceWS",
    "GetTradeDetailDataWS",
    "FetchTradeTableWS",
    "GetBestOfferTradeWS",
    "GetWorthGraphDataWS",
    "CheckMaintenanceWS",
    "GetPlayersOnlineMapWS",
)

_DISALLOWED_ENDPOINTS = (
    "DeleteAccountWS",
    "BuyTradeWS",
    "AdminGetDataWS",
    "SignInWS",
)


def _fixture(endpoint: str, payload: dict[str, object], *, classification: str = "runtime_verified") -> dict[str, object]:
    return {
        "fixture_id": f"m32-{endpoint}",
        "endpoint": endpoint,
        "build": "1069",
        "classification": classification,
        "provenance": {
            "source": "manual_redacted_capture",
            "captured_at": "2026-12-29T00:00:00Z",
            "notes": "synthetic offline test fixture",
        },
        "redaction": {"redacted": True},
        "payload": payload,
    }


def test_supported_endpoints_cover_profile_and_all_safe_readonly_controllers() -> None:
    assert len(PROFILE_SUPPORTED_ENDPOINTS) == 10
    assert PROFILE_SUPPORTED_ENDPOINTS <= SUPPORTED_ENDPOINTS
    assert len(SUPPORTED_ENDPOINTS) == 95

    controllers = SchemaLoader(_default_protocol_root()).load_controllers()
    safe_endpoints = {
        name
        for name, meta in controllers.items()
        if meta.safety_class in {SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED}
    }
    assert safe_endpoints == SUPPORTED_ENDPOINTS
    for endpoint in _DISALLOWED_ENDPOINTS:
        assert endpoint not in SUPPORTED_ENDPOINTS


@pytest.mark.parametrize("endpoint", _NEW_READONLY_ENDPOINTS)
def test_import_readonly_fixture_redacts_secrets_and_never_auto_verifies(endpoint: str) -> None:
    secret = f"SECRET_{endpoint}_TOKEN"
    doc = _fixture(
        endpoint,
        {
            "session": secret,
            "data": {"ok": True, "count": 3},
            "auth": {"Authorization": "Bearer topsecret"},
        },
        classification="runtime_verified",
    )
    imported, report = import_fixture_json(json.dumps(doc))

    assert imported.endpoint == endpoint
    assert imported.status.value != "runtime_verified"
    assert report.status.value != "runtime_verified"
    assert imported.redaction.redacted is True

    serialized_imported = json.dumps(imported.to_dict())
    serialized_report = json.dumps(report.to_dict())
    assert secret not in serialized_imported
    assert secret not in serialized_report
    assert "Bearer topsecret" not in serialized_imported
    assert "Bearer topsecret" not in serialized_report
    assert "<REDACTED>" in serialized_imported

    assert not any(issue.code == "unsupported_endpoint" for issue in imported.validation.issues)

    contract = build_schema_contract_from_fixture(imported)
    assert contract.endpoint == endpoint
    assert contract.verification_status != "runtime_verified"
    paths = {f.field_path for f in contract.fields}
    assert "payload.data.ok" in paths
    assert "payload.data.count" in paths


@pytest.mark.parametrize("endpoint", _DISALLOWED_ENDPOINTS)
def test_disallowed_endpoints_still_rejected_with_unsupported_endpoint(endpoint: str) -> None:
    imported, report = import_fixture_json(json.dumps(_fixture(endpoint, {"ok": True})))

    assert imported.status.value == "incomplete"
    assert report.status.value == "incomplete"
    issues = [issue for issue in imported.validation.issues if issue.code == "unsupported_endpoint"]
    assert len(issues) == 1
    assert "read-only evidence pipeline" in issues[0].message


def test_build_readonly_schema_inventory_covers_all_92_safe_controllers() -> None:
    inv = build_readonly_schema_inventory()
    assert len(inv) == 95
    assert set(inv.keys()) == SUPPORTED_ENDPOINTS
    for endpoint in _DISALLOWED_ENDPOINTS:
        assert endpoint not in inv

    for endpoint, entry in inv.items():
        assert entry["endpoint"] == endpoint
        assert entry["safety_class"] in {SafetyClass.PUBLIC_READ_ONLY.value, SafetyClass.SESSION_SCOPED.value}
        assert isinstance(entry["role"], str) and entry["role"]
        assert entry["evidence_status"] != "runtime_verified"
        contract = entry["contract"]
        assert contract is not None
        assert contract["verification_status"] != "runtime_verified"
        assert entry["summary"] is not None


def test_build_readonly_schema_inventory_accepts_parent_repo_dir() -> None:
    repo_root = _default_protocol_root()
    inv_from_root = build_readonly_schema_inventory(protocol_root=repo_root)
    inv_from_ctrl = build_readonly_schema_inventory(protocol_root=repo_root / "protocol" / "controllers")
    assert set(inv_from_root.keys()) == set(inv_from_ctrl.keys())
    assert len(inv_from_root) == 95


def test_build_readonly_schema_inventory_missing_custom_dir_is_empty(tmp_path: Path) -> None:
    assert build_readonly_schema_inventory(protocol_root=tmp_path / "missing") == {}


def test_build_profile_schema_inventory_remains_backward_compatible() -> None:
    inv = build_profile_schema_inventory()
    assert set(inv.keys()) == PROFILE_SUPPORTED_ENDPOINTS
    assert len(inv) == 10
    eq = inv["GetEquipmentDataWS"]
    assert eq["summary"]["classification"] == "runtime_observed_metadata"
    assert "runtime_payload_fixture_missing" in eq["contract"]["unresolved_fields"]
    assert eq["contract"]["verification_status"] != "runtime_verified"
