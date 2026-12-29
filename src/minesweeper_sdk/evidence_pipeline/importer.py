"""Import and validate user-supplied runtime profile fixtures.

No network access. No account access. No automatic runtime verification.
"""

import json
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .._version import __version__
from ..config import _default_protocol_root
from ..models import SafetyClass
from ..schemas.loader import SchemaLoader
from .comparison import compare_fixture_to_decoders
from .models import (
    EvidenceReport,
    FixtureClassification,
    RedactionSummary,
    ValidationIssue,
    ValidationResult,
    VerificationStatus,
)
from .redaction import REDACTED_VALUE, redact_sensitive_data

MAX_FIXTURE_BYTES = 256 * 1024

# Original M16/M17 profile/equipment endpoints preserved for backward compatibility.
PROFILE_SUPPORTED_ENDPOINTS: frozenset[str] = frozenset(
    {
        "GetUserDetailDataWS",
        "GetEquipmentDataWS",
        "GetUserItemsWS",
        "GetCustomTalentsDataWS",
        "GetCustomTalentDetailDataWS",
        # M17 profile-related read endpoints (schema verification scope; no runtime capture performed).
        "GetEqQualityWS",
        "GetTalentsDataWS",
        "GetMercySystemWS",
        "GetTalentPointsTableWS",
        "GetSkillPointsTableWS",
    }
)

_safe_ctrls = SchemaLoader(_default_protocol_root()).load_controllers()

# Endpoints we can structurally/semantically compare in the read-only evidence pipeline.
# Covers all original M16/M17 profile endpoints plus all safe read-only controllers.
SUPPORTED_ENDPOINTS: frozenset[str] = PROFILE_SUPPORTED_ENDPOINTS | frozenset(
    name
    for name, meta in _safe_ctrls.items()
    if meta.safety_class in {SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED}
)

_KNOWN_ENDPOINTS: frozenset[str] = SUPPORTED_ENDPOINTS
_REQUIRED_METADATA_FIELDS = ("endpoint", "build", "classification")


class EvidencePipelineError(ValueError):
    """Base error for evidence pipeline failures."""


class FixtureImportError(EvidencePipelineError):
    """Raised when a fixture cannot be imported."""


class FixtureValidationError(EvidencePipelineError):
    """Raised when a fixture fails required validation."""


class FixtureRedactionError(EvidencePipelineError):
    """Raised when redaction cannot be safely applied."""


@dataclass(frozen=True, slots=True)
class ImportedFixture:
    """A validated, redacted fixture ready for reporting or safe storage."""

    fixture_id: str
    endpoint: str | None
    build: str | None
    classification: FixtureClassification
    status: VerificationStatus
    payload: dict[str, Any]
    redaction: RedactionSummary
    validation: ValidationResult
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fixture_id": self.fixture_id,
            "endpoint": self.endpoint,
            "build": self.build,
            "classification": self.classification.value,
            "status": self.status.value,
            "payload": deepcopy(self.payload),
            "provenance": dict(self.provenance),
            "redaction": self.redaction.to_dict(),
            "validation": self.validation.to_dict(),
        }


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_json_size(data: Any) -> int:
    try:
        return len(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    except Exception as exc:
        raise FixtureImportError("Fixture is not JSON-serializable") from exc


def _as_str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value).strip()
        return text or None
    return None


def _extract_payload(doc: dict[str, Any]) -> dict[str, Any] | None:
    for key in ("payload", "data", "response", "body", "response_payload"):
        value = doc.get(key)
        if isinstance(value, dict):
            return value
    return None


def _extract_provenance(doc: dict[str, Any]) -> dict[str, Any]:
    prov = doc.get("provenance")
    if isinstance(prov, dict):
        return dict(prov)
    out: dict[str, Any] = {}
    for key in (
        "source",
        "source_type",
        "captured_at",
        "capture_timestamp",
        "captured_by",
        "captured_via",
        "account_context",
        "notes",
        "redacted_by",
        "redacted_at",
    ):
        if key in doc:
            out[key] = doc[key]
    return out


def _normalize_classification(raw: Any) -> FixtureClassification | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip().lower()
    for member in FixtureClassification:
        if member.value == value:
            return member
    return None


def _contains_redaction_marker(value: Any) -> bool:
    if value == REDACTED_VALUE:
        return True
    if isinstance(value, dict):
        return any(_contains_redaction_marker(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_redaction_marker(v) for v in value)
    return False


def _validate_schema_and_metadata(doc: dict[str, Any]) -> tuple[list[ValidationIssue], list[str], dict[str, Any]]:
    issues: list[ValidationIssue] = []
    missing: list[str] = []

    endpoint = _as_str_or_none(doc.get("endpoint") or doc.get("controller") or doc.get("rpc"))
    build = _as_str_or_none(doc.get("build") or doc.get("build_version") or doc.get("client_build"))
    classification = _normalize_classification(doc.get("classification"))

    if endpoint is None:
        missing.append("endpoint")
        issues.append(ValidationIssue("error", "missing_endpoint", "Missing required endpoint metadata.", "endpoint"))
    elif endpoint not in _KNOWN_ENDPOINTS:
        issues.append(
            ValidationIssue(
                "error",
                "unsupported_endpoint",
                f"Unsupported endpoint for read-only evidence pipeline: {endpoint}",
                "endpoint",
            )
        )

    if build is None:
        missing.append("build")
        issues.append(ValidationIssue("error", "missing_build", "Missing required build/build_version metadata.", "build"))

    if classification is None:
        missing.append("classification")
        issues.append(
            ValidationIssue(
                "error",
                "missing_or_invalid_classification",
                "Missing or invalid classification; expected template|synthetic|static_observed|runtime_candidate|runtime_verified.",
                "classification",
            )
        )

    payload = _extract_payload(doc)
    if payload is None:
        issues.append(
            ValidationIssue(
                "error",
                "missing_payload_object",
                "Fixture must include an object payload under 'payload', 'data', 'response', 'body', or 'response_payload'.",
                "payload",
            )
        )

    provenance = _extract_provenance(doc)
    capture_ts = _as_str_or_none(
        provenance.get("captured_at")
        or provenance.get("capture_timestamp")
        or doc.get("captured_at")
        or doc.get("capture_timestamp")
    )
    if capture_ts is None:
        issues.append(
            ValidationIssue(
                "warning",
                "missing_capture_timestamp",
                "Capture timestamp is missing; provenance is incomplete.",
                "provenance.captured_at",
            )
        )
    else:
        # Basic ISO-8601 sanity check; do not guess.
        try:
            datetime.fromisoformat(capture_ts.replace("Z", "+00:00"))
        except ValueError:
            issues.append(
                ValidationIssue(
                    "warning",
                    "invalid_capture_timestamp",
                    "Capture timestamp is not valid ISO-8601; provenance is incomplete.",
                    "provenance.captured_at",
                )
            )

    source = provenance.get("source") or provenance.get("source_type") or provenance.get("captured_via")
    if _as_str_or_none(source) is None:
        issues.append(
            ValidationIssue(
                "warning",
                "missing_provenance_source",
                "Provenance source is missing; cannot determine fixture origin.",
                "provenance.source",
            )
        )

    redaction_declared = doc.get("redaction") is True or (
        isinstance(doc.get("redaction"), dict) and bool(doc["redaction"].get("redacted"))
    )
    if not redaction_declared and not _contains_redaction_marker(payload) and not _contains_redaction_marker(provenance):
        issues.append(
            ValidationIssue(
                "warning",
                "redaction_not_declared",
                "Fixture does not declare redaction and no redaction markers were found; treat as untrusted until reviewed.",
                "redaction",
            )
        )

    # Structural constraints for known payload shapes.
    if payload is not None and endpoint == "GetUserDetailDataWS":
        user = payload.get("user")
        if user is not None and not isinstance(user, dict):
            issues.append(
                ValidationIssue(
                    "error",
                    "invalid_payload_shape",
                    "GetUserDetailDataWS.payload.user must be an object when present.",
                    "payload.user",
                )
            )
    if payload is not None and endpoint == "GetUserItemsWS":
        for key in ("items", "eq"):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetUserItemsWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )
    if payload is not None and endpoint == "GetEquipmentDataWS":
        for key in ("slots", "availableEqItems", "bonuses", "actualBoosts", "refreshment", "userStat", "eq"):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetEquipmentDataWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetEqQualityWS":
        for key in ("eqQuality",):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetEqQualityWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetCustomTalentsDataWS":
        for key in ("userItems", "userCt", "customTalentData", "sales", "user"):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetCustomTalentsDataWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetCustomTalentDetailDataWS":
        for key in ("talent", "logs", "userData", "trade"):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetCustomTalentDetailDataWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetTalentsDataWS":
        # Shape varies; observed runtime payload type is dict. Keep permissive.
        pass

    if payload is not None and endpoint == "GetMercySystemWS":
        for key in ("mercySystem",):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list, str, int, float, bool)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetMercySystemWS.payload.{key} has unsupported type when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetTalentPointsTableWS":
        for key in ("expToTp",):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        f"GetTalentPointsTableWS.payload.{key} must be an object/list when present.",
                        f"payload.{key}",
                    )
                )

    if payload is not None and endpoint == "GetSkillPointsTableWS":
        for key in ("result",):
            if key in payload and payload[key] is not None and not isinstance(payload[key], (dict, list, str, int, float, bool)):
                issues.append(
                    ValidationIssue(
                        "error",
                        "invalid_payload_shape",
                        "GetSkillPointsTableWS.payload.result has unsupported type when present.",
                        f"payload.{key}",
                    )
                )

    meta = {
        "endpoint": endpoint,
        "build": build,
        "classification": classification,
        "payload": payload,
        "provenance": provenance,
        "capture_timestamp": capture_ts,
        "redaction_declared": redaction_declared or _contains_redaction_marker(payload) or _contains_redaction_marker(provenance),
    }
    return issues, missing, meta


def _determine_status(
    *,
    classification: FixtureClassification | None,
    issues: list[ValidationIssue],
    provenance: dict[str, Any],
    capture_timestamp: str | None,
    redaction_ok: bool,
) -> VerificationStatus:
    if classification is None:
        return VerificationStatus.INCOMPLETE
    has_errors = any(i.severity == "error" for i in issues)
    if has_errors:
        return VerificationStatus.INCOMPLETE

    # Pipeline never auto-verifies runtime evidence.
    if classification == FixtureClassification.TEMPLATE:
        return VerificationStatus.TEMPLATE
    if classification == FixtureClassification.SYNTHETIC:
        return VerificationStatus.SYNTHETIC
    if classification == FixtureClassification.STATIC_OBSERVED:
        return VerificationStatus.STATIC_OBSERVED

    # For runtime_candidate/runtime_verified claims, require provenance + capture time + redaction.
    source = _as_str_or_none(provenance.get("source") or provenance.get("source_type") or provenance.get("captured_via"))
    if source is None or capture_timestamp is None or not redaction_ok:
        return VerificationStatus.INCOMPLETE

    # Even when a fixture claims runtime_verified, this pipeline cannot independently
    # confirm the capture was real. It caps status at runtime_candidate.
    return VerificationStatus.RUNTIME_CANDIDATE


def _build_report(imported: ImportedFixture, *, decoder_comparisons: tuple[dict[str, Any], ...]) -> EvidenceReport:
    verified_facts: list[str] = []
    unverified: list[str] = []
    ambiguities: list[str] = []
    unresolved: list[str] = []

    # Verified facts are limited to what we can prove locally from the fixture.
    if imported.endpoint:
        verified_facts.append(f"Fixture declares endpoint '{imported.endpoint}'.")
    if imported.build:
        verified_facts.append(f"Fixture declares build '{imported.build}'.")
    verified_facts.append(f"Fixture classified as '{imported.classification.value}' by supplied metadata.")
    verified_facts.append(f"Pipeline status is '{imported.status.value}' (pipeline does not auto-verify runtime evidence).")
    if imported.redaction.redacted:
        verified_facts.append("Redaction was applied to one or more sensitive field paths before report generation.")

    if imported.status in {VerificationStatus.RUNTIME_CANDIDATE, VerificationStatus.INCOMPLETE, VerificationStatus.UNKNOWN}:
        unverified.append("No independent runtime verification was performed by this pipeline.")
    if imported.classification in {FixtureClassification.RUNTIME_CANDIDATE, FixtureClassification.RUNTIME_VERIFIED}:
        unverified.append("Runtime origin is user-declared; pipeline only checked structure/provenance metadata.")
    if imported.classification == FixtureClassification.RUNTIME_VERIFIED and imported.status != VerificationStatus.RUNTIME_VERIFIED:
        ambiguities.append("Fixture claims runtime_verified but pipeline capped status to avoid unproven verification.")

    for issue in imported.validation.issues:
        if issue.severity == "error" or issue.code in {"missing_capture_timestamp", "invalid_capture_timestamp", "missing_provenance_source", "redaction_not_declared"}:
            unresolved.append(f"{issue.code}: {issue.message}")

    # Decoder comparison observations are never "verified facts".
    for comp in decoder_comparisons:
        status = comp.get("status")
        if status in {"mismatch", "unknown", "unsupported", "error"}:
            unresolved.append(f"decoder:{comp.get('field_path', '<unknown>')}:{status}")

    return EvidenceReport(
        fixture_id=imported.fixture_id,
        endpoint=imported.endpoint,
        build=imported.build,
        capture_provenance=dict(imported.provenance),
        classification=imported.classification,
        status=imported.status,
        validation=imported.validation,
        redaction=imported.redaction,
        decoder_comparisons=decoder_comparisons,
        verified_facts=tuple(verified_facts),
        unverified_observations=tuple(unverified),
        ambiguities=tuple(ambiguities),
        unresolved_fields=tuple(dict.fromkeys(unresolved)),
    )


def import_fixture_json(
    raw_json: str,
    *,
    source_name: str = "<inline>",
    max_bytes: int = MAX_FIXTURE_BYTES,
    sensitive_keys: frozenset[str] | set[str] | None = None,
    redact_value_patterns: bool = False,
) -> tuple[ImportedFixture, EvidenceReport]:
    """Parse, redact, validate, and report on a fixture JSON string."""
    raw_size = len(raw_json.encode("utf-8"))
    if raw_size > max_bytes:
        raise FixtureImportError(f"Fixture exceeds max size ({raw_size} bytes > {max_bytes} bytes)")

    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise FixtureImportError(f"Malformed JSON fixture: {exc.msg} at line {exc.lineno} column {exc.colno}") from exc

    if not isinstance(parsed, dict):
        raise FixtureImportError("Fixture root must be a JSON object")

    if _safe_json_size(parsed) > max_bytes:
        raise FixtureImportError(f"Fixture exceeds max size after parse ({max_bytes} bytes limit)")

    issues, missing, meta = _validate_schema_and_metadata(parsed)
    classification = meta["classification"]

    # Redact a deep copy before any storage/report payload is produced.
    try:
        redacted_doc, redaction = redact_sensitive_data(
            parsed,
            sensitive_keys=sensitive_keys,
            redact_value_patterns=redact_value_patterns,
        )
    except Exception:
        # Do not include exception text/value; it may contain sensitive payload fragments.
        raise FixtureRedactionError("Failed to redact fixture safely") from None

    if not isinstance(redacted_doc, dict):
        raise FixtureRedactionError("Redacted fixture root must remain a JSON object")

    # If fixture claimed to be redacted but sensitive keys remain detectable by key name,
    # refuse to mark as safe/redacted.
    remaining_sensitive_paths: list[str] = []

    def _scan_remaining(value: Any, path: str = "") -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                key = str(k)
                child = f"{path}.{key}" if path else key
                probe = {key: "x"}
                _, probe_summary = redact_sensitive_data(probe, sensitive_keys=sensitive_keys, redact_value_patterns=False)
                if probe_summary.redacted:
                    def _all_redacted(x: Any) -> bool:
                        if isinstance(x, dict):
                            return all(_all_redacted(vv) for vv in x.values())
                        if isinstance(x, list):
                            return all(_all_redacted(vv) for vv in x)
                        return bool(x == REDACTED_VALUE)

                    if not _all_redacted(v):
                        remaining_sensitive_paths.append(child)
                        continue
                _scan_remaining(v, child)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                _scan_remaining(item, f"{path}[{i}]")

    _scan_remaining(redacted_doc)
    if remaining_sensitive_paths:
        raise FixtureRedactionError(
            "Redaction could not guarantee removal of sensitive keys at: " + ", ".join(remaining_sensitive_paths[:10])
        )

    endpoint = meta["endpoint"]
    build = meta["build"]
    provenance = _extract_provenance(redacted_doc)
    capture_timestamp = meta["capture_timestamp"]
    declared_or_marked = bool(meta["redaction_declared"] or redaction.redacted or _contains_redaction_marker(redacted_doc))

    status = _determine_status(
        classification=classification,
        issues=issues,
        provenance=provenance,
        capture_timestamp=capture_timestamp,
        redaction_ok=declared_or_marked,
    )

    # If payload missing or classification invalid, keep status incomplete.
    if classification is None:
        classification = FixtureClassification.RUNTIME_CANDIDATE

    validation = ValidationResult(
        ok=not any(i.severity == "error" for i in issues),
        classification=classification,
        status=status,
        issues=tuple(issues),
        missing_metadata=tuple(missing),
        provenance_present=bool(_as_str_or_none(provenance.get("source") or provenance.get("source_type") or provenance.get("captured_via"))),
        redaction_declared=declared_or_marked,
    )

    fixture_id = _as_str_or_none(parsed.get("fixture_id")) or f"{endpoint or 'unknown'}-{build or 'unknown'}-{Path(source_name).stem}"
    payload = _extract_payload(redacted_doc) or {}

    imported = ImportedFixture(
        fixture_id=fixture_id,
        endpoint=endpoint,
        build=build,
        classification=classification,
        status=status,
        payload=deepcopy(payload),
        redaction=redaction,
        validation=validation,
        provenance=provenance,
    )

    comparisons = compare_fixture_to_decoders(imported)
    report = _build_report(imported, decoder_comparisons=comparisons)
    return imported, report


def load_fixture_file(
    path: str | Path,
    *,
    max_bytes: int = MAX_FIXTURE_BYTES,
    sensitive_keys: frozenset[str] | set[str] | None = None,
    redact_value_patterns: bool = False,
) -> tuple[ImportedFixture, EvidenceReport]:
    """Load a fixture from disk without mutating the source file."""
    target = Path(path).expanduser()
    try:
        size = target.stat().st_size
        if size > max_bytes:
            raise FixtureImportError(f"Fixture exceeds max size ({size} bytes > {max_bytes} bytes)")
        raw = target.read_text(encoding="utf-8")
    except FixtureImportError:
        raise
    except OSError as exc:
        raise FixtureImportError(f"Failed to read fixture file: {exc.__class__.__name__}") from exc
    return import_fixture_json(
        raw,
        source_name=target.name,
        max_bytes=max_bytes,
        sensitive_keys=sensitive_keys,
        redact_value_patterns=redact_value_patterns,
    )


def save_redacted_fixture(
    imported: ImportedFixture,
    path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Save only the redacted fixture payload/metadata. Never writes raw sensitive payload."""
    target = Path(path).expanduser()
    if target.exists() and not overwrite:
        raise FixtureImportError("Refusing to overwrite existing file")
    target.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "schema_version": 1,
        "fixture_id": imported.fixture_id,
        "endpoint": imported.endpoint,
        "build": imported.build,
        "classification": imported.classification.value,
        "status": imported.status.value,
        "provenance": dict(imported.provenance),
        "redaction": imported.redaction.to_dict(),
        "validation": imported.validation.to_dict(),
        "payload": deepcopy(imported.payload),
        "generated_by": {"component": "minesweeper_sdk.evidence_pipeline", "version": __version__},
        "generated_at": _utc_now_iso(),
    }
    target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def import_fixture_file(
    path: str | Path,
    *,
    max_bytes: int = MAX_FIXTURE_BYTES,
    sensitive_keys: frozenset[str] | set[str] | None = None,
    redact_value_patterns: bool = False,
) -> tuple[ImportedFixture, EvidenceReport]:
    """Alias for load_fixture_file() to match the M16 pipeline naming."""
    return load_fixture_file(
        path,
        max_bytes=max_bytes,
        sensitive_keys=sensitive_keys,
        redact_value_patterns=redact_value_patterns,
    )
