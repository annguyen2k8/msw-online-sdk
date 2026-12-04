# Handoff: Runtime Profile Fixture Pipeline (M16)

## What was implemented (local-only)
- Added `src/minesweeper_sdk/evidence_pipeline/` package for user-supplied, redacted runtime profile fixtures:
  - `models.py`: typed models for classification/status (`template|synthetic|static_observed|runtime_candidate|runtime_verified`), validation issues/result, redaction summary, and `EvidenceReport` (includes non-claims and never treats pipeline output as auto-verified runtime proof).
  - `redaction.py`: key-based case-insensitive redaction (nested dict/list/tuple aware) with deep copy, fail-closed handling for unsafe-to-copy values, optional narrow value-pattern redaction, and redaction summary (paths/rules only, no original sensitive values).
  - `importer.py`: JSON import/load/save helpers with size guard (`MAX_FIXTURE_BYTES=256KiB`), required metadata/schema validation, provenance checks, unsupported endpoint rejection for M16 scope, safe redacted-only save (`overwrite=False` default), and report generation. No source fixture mutation/overwrite.
  - `comparison.py`: observational decoder comparison against existing M14/M15 `equipment_codec` decoders (`decode_equipment_item_type`, `resolve_equipment_item_type`, `is_probably_encoded_equipment_item_type`, `classify_inventory_item_id`) when present; preserves raw values, never mutates payload, never upgrades verification status.
  - `__init__.py`: public package exports.
- Integrated with existing M14/M15 surfaces by using the real `equipment_codec` decoder API (not the misplaced draft that assumed missing decoders).
- Exported M16 pipeline API from `src/minesweeper_sdk/__init__.py` (additive/backward-compatible).
- Added docs:
  - `docs/API_REFERENCE.md` M16 section (scope, API, behavior/limits, non-auto-verification).
  - `docs/QUICKSTART.md` M16 local-only example.
  - `evidence/RUNTIME_PROFILE_EVIDENCE_GUIDE.md` (user redaction/import guide).
  - `evidence/README.md` links to template + M16 guide.

## Supported M16 endpoint scope
- `GetUserDetailDataWS`
- `GetEquipmentDataWS`
- `GetUserItemsWS`
- `GetCustomTalentsDataWS`
- `GetCustomTalentDetailDataWS`

## Safety / boundary guarantees (enforced by code design)
- No login/2FA, no session/credential file reads, no authenticated RPC calls, no transactions/account changes.
- No network capture/requests; pipeline only processes user-supplied local JSON data.
- No synthetic runtime evidence generation and no auto-promotion to `runtime_verified`.
- `runtime_verified`-claimed fixtures are capped to `runtime_candidate` when structure/provenance/redaction checks pass (pipeline cannot independently verify runtime origin); otherwise `incomplete`.
- Redaction is best-effort and key-based; reports include redacted field paths/rules but not original sensitive values. Manual review is still required.

## Files changed (M16)
- `src/minesweeper_sdk/evidence_pipeline/__init__.py`
- `src/minesweeper_sdk/evidence_pipeline/models.py`
- `src/minesweeper_sdk/evidence_pipeline/redaction.py`
- `src/minesweeper_sdk/evidence_pipeline/importer.py`
- `src/minesweeper_sdk/evidence_pipeline/comparison.py`
- `src/minesweeper_sdk/__init__.py`
- `tests/unit/test_runtime_profile_evidence_pipeline.py`
- `docs/API_REFERENCE.md`
- `docs/QUICKSTART.md`
- `evidence/README.md`
- `evidence/RUNTIME_PROFILE_EVIDENCE_GUIDE.md`
- `docs/dev/HANDOFF_PROFILE_RUNTIME_PIPELINE.md`

## Test results
- Targeted (main repo, `PYTHONPATH=src`):
  - `pytest -q tests/unit/test_runtime_profile_evidence_pipeline.py tests/unit/test_m14_inventory_equipment_schema.py tests/unit/test_m15_runtime_profile_evidence.py` => **27 passed**.
- Full suite (main repo, `PYTHONPATH=src`):
  - `pytest -q` => **237 passed, 1 skipped**.
- Static sanity:
  - `python -m compileall -q src/minesweeper_sdk` => passed.
  - `python -m mypy src/minesweeper_sdk/evidence_pipeline` => **not runnable in this environment** (mypy 2.4.1 crashed with local `ast_serialize` native extension import error: missing `PyExc_TypeError` symbol; not a code assertion from this change).
  - `ruff` not installed in this environment.

## Evidence status / limits
- No real runtime profile fixtures for target endpoints were available in repo evidence (same blocker as M15: no `GetUserItemsWS`/`GetEquipmentDataWS`/related runtime payload fixtures in `evidence/LIVE_VERIFIED/*`).
- M16 therefore provides import/redaction/validation/report infrastructure only; it does **not** claim runtime verification of M14/M15 decoders.
- Decoder comparisons are observational and may report unknown/unsupported/mismatch/error without mutating source payloads.

## Recovery note (misplaced implementation)
- Misplaced M16 artifacts were inspected in `~/minesweeper-online` (separate non-git directory) and were **not copied blindly** into `~/msw-online-sdk`.
- The main-repo implementation was adapted to existing M14/M15 APIs and repo conventions. No files in `~/minesweeper-online` were modified/deleted/moved during recovery.
- Unrelated dirty file left untouched: `examples/auth/authenticated_quickstart.py`.
