"""Typed models for the runtime profile evidence pipeline (M16, local-only)."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class FixtureClassification(StrEnum):
    """Classification for an imported fixture. Only runtime_verified is a verified claim."""

    TEMPLATE = "template"
    SYNTHETIC = "synthetic"
    STATIC_OBSERVED = "static_observed"
    RUNTIME_CANDIDATE = "runtime_candidate"
    RUNTIME_VERIFIED = "runtime_verified"


class VerificationStatus(StrEnum):
    """Report-level status. Pipeline never emits runtime_verified automatically."""

    TEMPLATE = "template"
    SYNTHETIC = "synthetic"
    STATIC_OBSERVED = "static_observed"
    RUNTIME_CANDIDATE = "runtime_candidate"
    RUNTIME_VERIFIED = "runtime_verified"
    UNKNOWN = "unknown"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single validation issue discovered during fixture import/validation."""

    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class RedactionSummary:
    """Summary of redaction actions without exposing original sensitive values."""

    redacted: bool
    redacted_field_paths: tuple[str, ...] = ()
    redaction_rule_names: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "redacted": self.redacted,
            "redacted_field_paths": list(self.redacted_field_paths),
            "redaction_rule_names": list(self.redaction_rule_names),
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Structured validation outcome for a fixture."""

    ok: bool
    classification: FixtureClassification
    status: VerificationStatus
    issues: tuple[ValidationIssue, ...] = ()
    missing_metadata: tuple[str, ...] = ()
    provenance_present: bool = False
    redaction_declared: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "classification": self.classification.value,
            "status": self.status.value,
            "issues": [i.to_dict() for i in self.issues],
            "missing_metadata": list(self.missing_metadata),
            "provenance_present": self.provenance_present,
            "redaction_declared": self.redaction_declared,
        }


@dataclass(frozen=True, slots=True)
class EvidenceReport:
    """Structured evidence report for an imported runtime profile fixture."""

    fixture_id: str
    endpoint: str | None
    build: str | None
    capture_provenance: dict[str, Any]
    classification: FixtureClassification
    status: VerificationStatus
    validation: ValidationResult
    redaction: RedactionSummary
    decoder_comparisons: tuple[dict[str, Any], ...]
    verified_facts: tuple[str, ...]
    unverified_observations: tuple[str, ...]
    ambiguities: tuple[str, ...]
    unresolved_fields: tuple[str, ...]

    @property
    def is_runtime_verified(self) -> bool:
        return self.status == VerificationStatus.RUNTIME_VERIFIED

    @property
    def is_runtime_candidate(self) -> bool:
        return self.status == VerificationStatus.RUNTIME_CANDIDATE

    @property
    def is_static_observed(self) -> bool:
        return self.classification == FixtureClassification.STATIC_OBSERVED

    @property
    def is_synthetic(self) -> bool:
        return self.classification == FixtureClassification.SYNTHETIC

    @property
    def is_template(self) -> bool:
        return self.classification == FixtureClassification.TEMPLATE

    def to_dict(self) -> dict[str, Any]:
        return {
            "fixture_id": self.fixture_id,
            "endpoint": self.endpoint,
            "build": self.build,
            "capture_provenance": dict(self.capture_provenance),
            "classification": self.classification.value,
            "status": self.status.value,
            "is_runtime_verified": self.status == VerificationStatus.RUNTIME_VERIFIED,
            "is_runtime_candidate": self.status == VerificationStatus.RUNTIME_CANDIDATE,
            "is_static_observed": self.classification == FixtureClassification.STATIC_OBSERVED,
            "is_synthetic": self.classification == FixtureClassification.SYNTHETIC,
            "is_template": self.classification == FixtureClassification.TEMPLATE,
            "validation": self.validation.to_dict(),
            "redaction": self.redaction.to_dict(),
            "decoder_comparisons": [dict(c) for c in self.decoder_comparisons],
            "verified_facts": list(self.verified_facts),
            "unverified_observations": list(self.unverified_observations),
            "ambiguities": list(self.ambiguities),
            "unresolved_fields": list(self.unresolved_fields),
            "non_claims": [
                "Template or synthetic fixtures are not runtime evidence.",
                "Structural validation does not verify decoder correctness.",
                "This pipeline does not perform network capture or account access.",
                "Pipeline never auto-promotes fixtures to runtime_verified.",
            ],
        }
