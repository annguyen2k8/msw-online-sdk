# Runtime Profile Fixture Evidence Guide (M16)

This guide describes how to prepare a **user-supplied, redacted** runtime profile fixture for the M16 local evidence pipeline.

## Boundaries (strict)

- The pipeline does **not** log in, perform 2FA, call authenticated RPCs, access local session/credential stores, or make network requests.
- You must capture/export data yourself, outside this SDK, and only provide data you are allowed to share.
- **Template/synthetic fixtures are not runtime evidence.**
- The pipeline **never auto-promotes** a fixture to `runtime_verified`.
- Redaction is **key-based and best-effort**. It cannot guarantee removal of all sensitive data.

## Supported endpoints (M16/M17 scope)

- `GetUserDetailDataWS`
- `GetEquipmentDataWS`
- `GetUserItemsWS`
- `GetCustomTalentsDataWS`
- `GetCustomTalentDetailDataWS`
- `GetEqQualityWS`
- `GetTalentsDataWS`
- `GetMercySystemWS`
- `GetTalentPointsTableWS`
- `GetSkillPointsTableWS`

## Required metadata

A fixture must be a JSON object containing:

- `endpoint` (string): one of the supported endpoints.
- `build` (string): client/build version observed during capture (for example `"1064"`).
- `classification` (string): one of `template`, `synthetic`, `static_observed`, `runtime_candidate`, `runtime_verified`.
- `payload` (object): the response payload/body to analyze (redacted). (`response_payload`/`data`/`response`/`body` are also accepted.)

Recommended provenance fields:

- `fixture_id` (string)
- `provenance.source` (string): e.g. `"manual_redacted_capture"` (do not include secrets)
- `provenance.captured_at` (ISO-8601 timestamp)
- `provenance.notes` (string)
- `redaction` (`true` or object)

See also: `evidence/PROFILE_RUNTIME_FIXTURE_TEMPLATE.json` (M15 template; not runtime evidence).

## Minimal example (NOT runtime evidence)

```json
{
  "fixture_id": "example-template-get-user-items",
  "endpoint": "GetUserItemsWS",
  "build": "1064",
  "classification": "template",
  "provenance": {
    "source": "manual_template",
    "captured_at": "2026-01-01T00:00:00Z",
    "notes": "Template only. Replace with your own redacted data."
  },
  "redaction": {"redacted": true},
  "payload": {
    "userId": 0,
    "items": {"<itemType>": 1},
    "eq": {}
  }
}
```

## Redaction checklist (manual, before sharing)

Review and remove/mask any values that may be sensitive:

- session/token/ticket/cookie/authorization values
- device IDs, fingerprints, CSRF/XSRF secrets
- emails, phone numbers, IP addresses
- passwords/OTP/2FA codes
- any private identifiers you do not want to share

The importer applies key-based redaction (case-insensitive) for common sensitive keys and reports redacted field paths (not original values). If it cannot safely guarantee redaction, it refuses to save.

## Local usage (Python)

```python
from minesweeper_sdk.evidence_pipeline import load_fixture_file, save_redacted_fixture

imported, report = load_fixture_file("my_redacted_fixture.json")
# Save only redacted output (never writes raw source file)
save_redacted_fixture(imported, "evidence/local/redacted_fixture.json")

print(report.status.value)
print(report.to_dict())
```

## Report interpretation

- `runtime_candidate` means structure/provenance checks passed for a user-declared runtime candidate, but runtime was **not independently verified** by the pipeline.
- `template` / `synthetic` / `static_observed` remain non-runtime evidence classes.
- `incomplete` / `unknown` means required metadata/provenance/redaction guarantees are missing.
- Decoder comparison results are observational only; they do not prove decoder correctness.

## M17 schema verification (local-only)

After importing/redacting a fixture, you can build an evidence-bound schema contract:

```python
from minesweeper_sdk.evidence_pipeline import load_fixture_file, build_schema_contract_from_fixture

imported, _ = load_fixture_file("my_profile_fixture.redacted.json")
contract = build_schema_contract_from_fixture(imported, evidence_ref="local://manual-redacted")
print(contract.to_dict())
```

To compare two builds/fixtures for the same endpoint:

```python
from minesweeper_sdk.evidence_pipeline import compare_schema_contracts

drift = compare_schema_contracts(old_contract, new_contract)
print(drift.to_dict())
```

Interpretation rules:
- `added`/`removed` can be caused by incomplete fixtures; check `confidence` and `ambiguities`.
- `null` vs missing are different when observed; missing may still be unknown/optional.
- Dynamic keys (`*`) indicate ID/index maps; do not treat key names as fixed fields.
- `runtime_candidate` is not `runtime_verified`.

## Inventory/equipment metadata (M18 note)

`profile_metadata` / `equipment_codec` resolvers provide **static-observed** build-1064/en metadata only (local assets + static JS evidence). They do not create runtime inventory-name proof. Treat resolved labels as static evidence unless backed by user-supplied redacted runtime fixtures and explicit verification.

## Local-only recommendation

Store raw captures outside the repository. If you save anything into the repo, save only redacted fixtures and verify they contain no secrets.
