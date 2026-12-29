"""Runtime profile fixture import, redaction, validation, and evidence reporting.

This package handles user-supplied redacted runtime profile fixtures. It does not
perform network access, account access, or automatic runtime verification.
"""

from .comparison import compare_fixture_to_decoders, discover_decoders
from .importer import (
    MAX_FIXTURE_BYTES,
    PROFILE_SUPPORTED_ENDPOINTS,
    SUPPORTED_ENDPOINTS,
    EvidencePipelineError,
    FixtureImportError,
    FixtureRedactionError,
    FixtureValidationError,
    ImportedFixture,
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
from .schema_verification import (
    SchemaContract,
    SchemaDriftItem,
    SchemaDriftReport,
    SchemaFieldContract,
    build_contract_from_protocol_controller,
    build_profile_schema_inventory,
    build_readonly_schema_inventory,
    build_schema_contract_from_fixture,
    compare_schema_contracts,
    load_schema_contract,
    observe_payload_schema,
    save_schema_contract,
    summarize_schema_contract,
)

__all__ = [
    "DEFAULT_SENSITIVE_KEYS",
    "MAX_FIXTURE_BYTES",
    "PROFILE_SUPPORTED_ENDPOINTS",
    "REDACTED_VALUE",
    "SUPPORTED_ENDPOINTS",
    "EvidencePipelineError",
    "EvidenceReport",
    "FixtureClassification",
    "FixtureImportError",
    "FixtureRedactionError",
    "FixtureValidationError",
    "ImportedFixture",
    "RedactionSummary",
    "SchemaContract",
    "SchemaDriftItem",
    "SchemaDriftReport",
    "SchemaFieldContract",
    "ValidationIssue",
    "ValidationResult",
    "VerificationStatus",
    "build_contract_from_protocol_controller",
    "build_profile_schema_inventory",
    "build_readonly_schema_inventory",
    "build_schema_contract_from_fixture",
    "compare_fixture_to_decoders",
    "compare_schema_contracts",
    "discover_decoders",
    "import_fixture_file",
    "import_fixture_json",
    "load_fixture_file",
    "load_schema_contract",
    "observe_payload_schema",
    "redact_sensitive_data",
    "save_redacted_fixture",
    "save_schema_contract",
    "summarize_schema_contract",
]
