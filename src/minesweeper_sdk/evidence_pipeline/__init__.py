"""Runtime profile fixture import, redaction, validation, and evidence reporting.

This package handles user-supplied redacted runtime profile fixtures. It does not
perform network access, account access, or automatic runtime verification.
"""

from .comparison import compare_fixture_to_decoders, discover_decoders
from .importer import (
    EvidencePipelineError,
    FixtureImportError,
    FixtureRedactionError,
    FixtureValidationError,
    ImportedFixture,
    MAX_FIXTURE_BYTES,
    SUPPORTED_ENDPOINTS,
    import_fixture_file,
    import_fixture_json,
    load_fixture_file,
    save_redacted_fixture,
)
from .models import (
    EvidenceReport,
    FixtureClassification,
    RedactionSummary,
    ValidationIssue,
    ValidationResult,
    VerificationStatus,
)
from .redaction import DEFAULT_SENSITIVE_KEYS, REDACTED_VALUE, redact_sensitive_data

__all__ = [
    "DEFAULT_SENSITIVE_KEYS",
    "EvidencePipelineError",
    "EvidenceReport",
    "FixtureClassification",
    "FixtureImportError",
    "FixtureRedactionError",
    "FixtureValidationError",
    "ImportedFixture",
    "MAX_FIXTURE_BYTES",
    "REDACTED_VALUE",
    "RedactionSummary",
    "SUPPORTED_ENDPOINTS",
    "ValidationIssue",
    "ValidationResult",
    "VerificationStatus",
    "compare_fixture_to_decoders",
    "discover_decoders",
    "import_fixture_file",
    "import_fixture_json",
    "load_fixture_file",
    "redact_sensitive_data",
    "save_redacted_fixture",
]
