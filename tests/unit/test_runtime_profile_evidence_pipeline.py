"""Tests for M16 runtime profile fixture import/redaction/validation/reporting (local-only)."""

import json
from pathlib import Path

import pytest

from minesweeper_sdk.evidence_pipeline import (
    FixtureImportError,
    import_fixture_file,
    import_fixture_json,
    load_fixture_file,
    redact_sensitive_data,
    save_redacted_fixture,
)


def _base_fixture(**overrides):
    doc = {
        "fixture_id": "fx-1",
        "endpoint": "GetUserItemsWS",
        "build": "1064",
        "classification": "runtime_candidate",
        "provenance": {
            "source": "manual_redacted_capture",
            "captured_at": "2026-12-01T10:00:00Z",
            "notes": "user supplied",
        },
        "redaction": {"redacted": True},
        "payload": {
            "userId": 123,
            "items": [{"itemType": "5", "count": 2}],
            "eq": [],
        },
    }
    doc.update(overrides)
    return doc


def test_import_valid_json_fixture_and_report_shape() -> None:
    imported, report = import_fixture_json(json.dumps(_base_fixture()))
    assert imported.endpoint == "GetUserItemsWS"
    assert imported.classification.value == "runtime_candidate"
    # Pipeline cannot independently verify runtime capture.
    assert imported.status.value == "runtime_candidate"
    assert report.status.value == "runtime_candidate"
    assert report.is_runtime_candidate is True
    assert report.is_runtime_verified is False
    d = report.to_dict()
    assert d["fixture_id"] == "fx-1"
    assert d["endpoint"] == "GetUserItemsWS"
    assert d["build"] == "1064"
    assert "validation" in d and "redaction" in d and "decoder_comparisons" in d
    assert "non_claims" in d


def test_malformed_json_rejected() -> None:
    with pytest.raises(FixtureImportError, match="Malformed JSON"):
        import_fixture_json("{not json")


def test_missing_endpoint_or_build_marks_incomplete() -> None:
    doc = _base_fixture()
    del doc["endpoint"]
    imported, report = import_fixture_json(json.dumps(doc))
    assert imported.status.value == "incomplete"
    assert any(i.code == "missing_endpoint" for i in imported.validation.issues)

    doc2 = _base_fixture()
    del doc2["build"]
    imported2, _ = import_fixture_json(json.dumps(doc2))
    assert imported2.status.value == "incomplete"
    assert any(i.code == "missing_build" for i in imported2.validation.issues)


def test_nested_sensitive_fields_redacted_and_paths_reported_without_values() -> None:
    secret = "TOPSECRET_SESSION_TOKEN"
    doc = _base_fixture(
        payload={
            "session": secret,
            "profile": {"email": "user@example.com", "nested": {"ticket": "abc123"}},
            "items": [{"itemType": "5", "auth": {"Authorization": "Bearer xyz"}}],
        }
    )
    imported, report = import_fixture_json(json.dumps(doc))
    # original secret must not appear in redacted payload/report
    redacted_json = json.dumps(imported.to_dict())
    report_json = json.dumps(report.to_dict())
    assert secret not in redacted_json
    assert "user@example.com" not in redacted_json
    assert "abc123" not in redacted_json
    assert "Bearer xyz" not in redacted_json
    assert secret not in report_json
    assert imported.redaction.redacted is True
    paths = set(imported.redaction.redacted_field_paths)
    assert "payload.session" in paths
    assert "payload.profile.email" in paths
    assert "payload.profile.nested.ticket" in paths
    assert "payload.items[0].auth.Authorization" in paths


def test_mixed_case_sensitive_keys_and_nested_lists_dicts() -> None:
    doc = _base_fixture(
        payload={
            "SessionId": "sid",
            "TOKEN": "tok",
            "nested": [{"PassWord": "p", "ok": 1}, {"CoOkIe": "c"}],
        }
    )
    imported, _ = import_fixture_json(json.dumps(doc))
    p = imported.payload
    assert p["SessionId"] == "<REDACTED>"
    assert p["TOKEN"] == "<REDACTED>"
    assert p["nested"][0]["PassWord"] == "<REDACTED>"
    assert p["nested"][0]["ok"] == 1
    assert p["nested"][1]["CoOkIe"] == "<REDACTED>"


def test_redaction_does_not_change_non_sensitive_data() -> None:
    payload = {
        "user": {"id": 7, "username": "A", "country": "US", "online": True},
        "userStat": {"wins": 10, "losses": None, "tags": ["a", "b"]},
        "items": [{"itemType": "5", "count": 2}],
    }
    redacted, summary = redact_sensitive_data(payload)
    assert redacted == payload
    assert summary.redacted is False
    assert summary.redacted_field_paths == ()
    assert redacted is not payload  # deep copy


def test_source_fixture_not_overwritten_and_save_redacted_only(tmp_path: Path) -> None:
    src = tmp_path / "fixture.json"
    secret = "SECRET_RAW"
    doc = _base_fixture(payload={"session": secret, "items": []})
    src.write_text(json.dumps(doc), encoding="utf-8")
    original = src.read_text(encoding="utf-8")

    imported, _ = load_fixture_file(src)
    assert src.read_text(encoding="utf-8") == original

    out = tmp_path / "redacted.json"
    save_redacted_fixture(imported, out)
    saved = out.read_text(encoding="utf-8")
    assert secret not in saved
    assert "<REDACTED>" in saved
    # raw source still untouched
    assert src.read_text(encoding="utf-8") == original

    # refusing overwrite by default
    with pytest.raises(FixtureImportError, match="overwrite"):
        save_redacted_fixture(imported, out)


def test_template_and_synthetic_not_promoted() -> None:
    tpl = _base_fixture(classification="template")
    imp_tpl, rep_tpl = import_fixture_json(json.dumps(tpl))
    assert imp_tpl.status.value == "template"
    assert rep_tpl.to_dict()["is_template"] is True
    assert rep_tpl.to_dict()["is_runtime_verified"] is False

    syn = _base_fixture(classification="synthetic")
    imp_syn, rep_syn = import_fixture_json(json.dumps(syn))
    assert imp_syn.status.value == "synthetic"
    assert rep_syn.to_dict()["is_synthetic"] is True
    assert rep_syn.to_dict()["is_runtime_verified"] is False


def test_runtime_candidate_and_claimed_runtime_verified_are_not_auto_verified() -> None:
    cand = _base_fixture(classification="runtime_candidate")
    imp_cand, rep_cand = import_fixture_json(json.dumps(cand))
    assert imp_cand.status.value == "runtime_candidate"
    assert rep_cand.to_dict()["is_runtime_verified"] is False

    claimed = _base_fixture(classification="runtime_verified")
    imp_claimed, rep_claimed = import_fixture_json(json.dumps(claimed))
    # Claimed runtime_verified is capped; pipeline cannot independently verify.
    assert imp_claimed.status.value == "runtime_candidate"
    assert rep_claimed.to_dict()["is_runtime_verified"] is False
    assert any("capped" in a.lower() or "not independently" in a.lower() for a in rep_claimed.ambiguities + rep_claimed.unverified_observations)


def test_missing_provenance_or_unsupported_endpoint_or_oversize() -> None:
    # missing provenance -> incomplete for runtime candidate
    doc = _base_fixture()
    doc["provenance"] = {}
    imported, _ = import_fixture_json(json.dumps(doc))
    assert imported.status.value == "incomplete"
    assert any(i.code in {"missing_provenance_source", "missing_capture_timestamp"} for i in imported.validation.issues)

    # unsupported endpoint
    bad = _base_fixture(endpoint="DeleteAccountWS")
    imported_bad, _ = import_fixture_json(json.dumps(bad))
    assert imported_bad.status.value == "incomplete"
    assert any(i.code == "unsupported_endpoint" for i in imported_bad.validation.issues)

    # oversize
    huge = _base_fixture(payload={"blob": "x" * 5000})
    with pytest.raises(FixtureImportError, match="max size"):
        import_fixture_json(json.dumps(huge), max_bytes=1000)


def test_decoder_comparison_handles_real_decoders_and_unknown_ids_safely() -> None:
    # Main repo has M14/M15 decoders; comparison should use them without crashing.
    doc = _base_fixture(payload={"items": [{"itemType": "999999", "count": 1}], "eq": []})
    imported, report = import_fixture_json(json.dumps(doc))
    comps = report.decoder_comparisons
    assert isinstance(comps, tuple)
    assert len(comps) > 0
    # raw value preserved in comparison
    raw_values = [c.get("raw_value") for c in comps]
    assert "999999" in raw_values
    # summary should report available decoders (main repo integration)
    summary = [c for c in comps if c.get("status") == "summary"][0]
    assert "decode_equipment_item_type" in summary["decoded_value"]["available_decoders"]
    # no crash / no fake verification; statuses are observational
    allowed = {"match", "mismatch", "unknown", "unsupported", "error", "no_decoder_available", "summary"}
    assert {c["status"] for c in comps}.issubset(allowed)


def test_redaction_failure_does_not_leak_secret_in_error() -> None:
    # Simulate a value that cannot be safely copied; redaction must fail closed (redact value)
    # and must not leak the original secret in errors.
    class Bad:
        def __deepcopy__(self, memo):
            raise RuntimeError("boom SECRET_LEAK")

    redacted, summary = redact_sensitive_data({"ok": Bad()})
    assert redacted["ok"] == "<REDACTED>"
    assert summary.redacted is True
    assert "SECRET_LEAK" not in json.dumps(redacted)
    assert "SECRET_LEAK" not in str(summary)


def test_import_fixture_file_alias_and_unsupported_shape() -> None:
    # root must be object
    with pytest.raises(FixtureImportError, match="root must be a JSON object"):
        import_fixture_json(json.dumps([1, 2, 3]))

    # missing payload object
    bad = _base_fixture()
    del bad["payload"]
    imported, _ = import_fixture_json(json.dumps(bad))
    assert imported.status.value == "incomplete"
    assert any(i.code == "missing_payload_object" for i in imported.validation.issues)
