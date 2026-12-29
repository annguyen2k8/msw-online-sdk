"""Unit tests for M33 protocol schema enrichment and SchemaValidator hardening."""

from __future__ import annotations

import json
from typing import Any

import pytest

from minesweeper_sdk.exceptions import ValidationError
from minesweeper_sdk.models import ControllerMetadata
from minesweeper_sdk.schemas.validator import SchemaValidator
from tests.fixtures.paths import PROTOCOL_DIR, SRC_DIR

BUNDLED_PROTO_DIR = SRC_DIR / "minesweeper_sdk" / "_protocol_data" / "protocol"
VALID_SHAPES = {"list", "object", "null", "unknown"}
EXPECTED_WRAPPER_FIELDS = ["url", "dataType", "params", "limit", "offset"]


def _make_meta(
    controller: str = "TestWS",
    *,
    request_kind: str = "table_query_object",
    mapping_completeness: str = "complete",
    request_fields: dict[str, Any] | None = None,
) -> ControllerMetadata:
    return ControllerMetadata(
        controller=controller,
        role="main",
        category="test",
        communication_class="request-response",
        mapping_completeness=mapping_completeness,
        runtime_status="static-only",
        confidence="high",
        request_kind=request_kind,
        nullable_request=False,
        request_fields=request_fields or {},
    )


def test_event_catalog_payload_schemas_and_mirror() -> None:
    src_path = PROTOCOL_DIR / "EVENT_CATALOG.json"
    mirror_path = BUNDLED_PROTO_DIR / "EVENT_CATALOG.json"
    assert src_path.read_bytes() == mirror_path.read_bytes()

    catalog = json.loads(src_path.read_text(encoding="utf-8"))
    typed_events = catalog["typed_events"]
    assert len(typed_events) == 47

    required_existing_keys = {
        "event_name",
        "minified_class",
        "category",
        "direction",
        "correlation_id_behavior",
        "has_ue_decorator_handler",
        "runtime_status",
        "source_evidence",
    }
    required_schema_keys = {"shape", "observed_fields", "handler_signature", "evidence_label"}

    by_name: dict[str, dict[str, Any]] = {}
    for ev in typed_events:
        assert required_existing_keys.issubset(ev.keys())
        ps = ev["payload_schema"]
        assert required_schema_keys.issubset(ps.keys())
        assert ps["shape"] in VALID_SHAPES
        assert isinstance(ps["observed_fields"], list)
        assert isinstance(ps["handler_signature"], str) and ps["handler_signature"]
        assert "unresolved" not in ps["handler_signature"]
        assert "unbound" not in ps["handler_signature"]
        assert ps["evidence_label"] == "static-derived"
        by_name[ev["event_name"]] = ev

    api_schema = by_name["ApiEvent"]["payload_schema"]
    assert api_schema["shape"] == "list"
    assert api_schema["observed_fields"] == ["result"]
    assert api_schema["handler_signature"] == "response:[reqId,'ApiEvent',[result]]"

    assert by_name["GameResultEvent"]["payload_schema"]["shape"] == "list"
    assert len(by_name["GameResultEvent"]["payload_schema"]["observed_fields"]) == 7
    assert by_name["ContactsEvent"]["runtime_status"] == "confirmed"
    assert by_name["NotFoundEvent"]["payload_schema"]["observed_fields"] == []


def test_fetch_table_controllers_enriched_and_mirrored() -> None:
    src_files = sorted((PROTOCOL_DIR / "controllers").glob("Fetch*TableWS.json"))
    mirror_files = sorted((BUNDLED_PROTO_DIR / "controllers").glob("Fetch*TableWS.json"))
    assert len(src_files) >= 14
    assert [p.name for p in src_files] == [p.name for p in mirror_files]

    for src, mirror in zip(src_files, mirror_files, strict=True):
        assert src.read_bytes() == mirror.read_bytes(), f"Mirror mismatch for {src.name}"
        rec = json.loads(src.read_text(encoding="utf-8"))
        assert "runtime_verification" in rec
        assert "request_schema" in rec
        assert rec["table_query_wrapper_fields"] == EXPECTED_WRAPPER_FIELDS
        assert isinstance(rec["table_params_fields"], list)
        assert all(isinstance(k, str) and k for k in rec["table_params_fields"])
        assert rec["binding"] in {"table_a64_binding", "P_a64_binding", "direct_callsite"}
        if rec["controller"] != "FetchTradeTableWS":
            assert rec["request_schema"]["kind"] == "table_query_object"

    trade = json.loads((PROTOCOL_DIR / "controllers" / "FetchTradeTableWS.json").read_text(encoding="utf-8"))
    assert trade["binding"] == "direct_callsite"
    assert "userId" in trade["table_params_fields"]


def test_validator_table_query_object_valid_and_invalid() -> None:
    validator = SchemaValidator()
    meta = _make_meta("FetchBestResultTableWS", request_kind="table_query_object")

    valid_payload = {
        "url": "/ranking",
        "dataType": 3,
        "params": {"userId": 1, "level": 3},
        "limit": 100,
        "offset": 0,
    }
    assert validator.validate_request(meta, valid_payload) == valid_payload
    assert validator.validate_request(meta, {"dataType": 1}) == {"dataType": 1}
    assert validator.validate_request(meta, {"dataType": 2, "limit": 0, "offset": 0}) == {
        "dataType": 2,
        "limit": 0,
        "offset": 0,
    }

    with pytest.raises(ValidationError):
        validator.validate_request(meta, None)
    with pytest.raises(ValidationError):
        validator.validate_request(meta, ["not", "a", "dict"])
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"dataType": 4})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"dataType": True})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"limit": True})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"limit": -1})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"offset": -5})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"offset": False})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"params": ["bad"]})
    with pytest.raises(ValidationError):
        validator.validate_request(meta, {"url": 123})


def test_validator_strict_mode_on_complete_object_schema() -> None:
    validator = SchemaValidator()
    complete_meta = _make_meta(
        "SearchUserWS",
        request_kind="object",
        mapping_completeness="complete",
        request_fields={
            "query": {"type": "string", "nullable": False},
            "isFinal": {"type": "boolean", "nullable": False},
            "note": {"type": "string", "nullable": True},
        },
    )

    # Default strict=False stays backward-compatible
    assert validator.validate_request(complete_meta, {"query": "abc"}) == {"query": "abc"}

    # strict=True enforces non-nullable declared fields
    with pytest.raises(ValidationError, match="isFinal"):
        validator.validate_request(complete_meta, {"query": "abc"}, strict=True)

    # Optional/nullable field may be omitted even in strict mode
    assert validator.validate_request(complete_meta, {"query": "abc", "isFinal": True}, strict=True) == {
        "query": "abc",
        "isFinal": True,
    }

    # Partial mapping_completeness does not enforce missing fields under strict=True
    partial_meta = _make_meta(
        "PartialWS",
        request_kind="object",
        mapping_completeness="partial",
        request_fields={"query": {"type": "string", "nullable": False}},
    )
    assert validator.validate_request(partial_meta, {}, strict=True) == {}
