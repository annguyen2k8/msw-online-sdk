# Handoff — `msw-online-sdk` `v0.11.0` (M31–M36 Completion)

## Verified Baseline & Branch State

- **Repository**: `msw-online-sdk` (`https://github.com/annguyen2k8/msw-online-sdk.git`)
- **Upstream `main`**: `dac1170bcdf0b64fa016c6b5888bc16cebfb9d68`
- **Release branch**: `feat/m35-cleanup-cli-option1-and-v0110` (target release: **`v0.11.0`**, stacked on `chore/sdk-codebase-cleanup` -> `feat/m31` -> `feat/m32` -> `feat/m33` -> `feat/m34` -> `feat/m35` -> `feat/m36`)
- **Completed milestone chain**:
  - `ba90908` (`feat/m31-api-inventory-and-audit`) — full API inventory audit & registry sync
  - `dfd672d` (`feat/m32-readonly-expansion-and-evidence`) — read-only expansion (+23 wrappers), `None`/`bool` edge-case fixes, `evidence_pipeline` expansion, opt-in live read-only verifier
  - `fd6ad49` (`feat/m33-events-protocol-and-build-1089`) — typed events completion (`47` typed + `9` protocol + `4` synthetic), schema enrichment (`47` events + `15` `Fetch*TableWS`), Build `1089` catalog sync (`254` controllers, +3 wrappers), live re-probe
  - `d08613f` (`feat/m34-write-api-assessment-and-safety-v2`) — Safety Policy v2 (`WritePolicyConfig` / `WriteRiskTier`), reclassification of all `16` `Unknown` controllers (`0` `Unknown`, +4 wrappers), [`docs/WRITE_API_ASSESSMENT.md`](WRITE_API_ASSESSMENT.md)
  - `28bcf62` (`feat/m35-cleanup-cli-option1-and-v0110`) — Option 1 CLI consolidation (`msw-sdk info`/`inspect` + deprecation warning on legacy `minesweeper-sdk`), version bump `0.10.0 -> 0.11.0`, quickstart reconciliation, CI exclusion removal, and docs sync
  - `8937f30` (`feat/m36-dynamic-metadata-and-build-1089-catalog`, fast-forward merged into `feat/m35-cleanup-cli-option1-and-v0110`) — bundled Build `1089` language catalog (`511` records), `parse_locale_messages_js()`, 3-tier `sync_metadata_catalog()` cache, `client.refresh_metadata_catalog()`, and live CLI integration (`Unknown items: 27 -> 1`)
- **5 pre-existing dirty M25/quickstart files reconciled**:
  - `examples/auth/authenticated_quickstart.py`: `import json` moved to top-level stdlib imports, `profile is not None` guard added, and 3 Ruff `UP041` (`asyncio.TimeoutError`) errors fixed; CI `--exclude`/`--skip` flags removed.
  - `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`: verified read-only (0 broken links, 0 secret-pattern matches).
  - Local dump `output.txt` remains ignored via `.gitignore` and untouched.

## Verified Architecture & Coverage (`v0.11.0`)

`minesweeper-sdk` (`src/minesweeper_sdk/`) is the authoritative async Python `>=3.14` protocol and domain SDK for `minesweeper.online`.

- **Canonical protocol catalog**: Build `1089` sync (`254` WS controllers, `11` HTTP endpoints, `47` typed events with `payload_schema`, `9` protocol events, `4` synthetic SDK events, `15` enriched `Fetch*TableWS` schemas), mirrored under `src/minesweeper_sdk/_protocol_data/protocol/`.
- **Safety & coverage metrics**:
  - `total_controllers`: **`254`** (`+4` from build `1064` baseline of `250`)
  - `unknown_safety_count` (`Unknown`): **`0`** (all `16` former `Unknown` controllers reclassified in M34)
  - `safe_read_and_session`: **`99`** (`78` `PublicReadOnly` + `21` `SessionScoped`)
  - `non_read_controllers`: **`155`** (`32` `high_risk_financial`, `36` `gameplay_and_progression`, `19` `low_risk_state`, `19` `sensitive_account`, `49` `permanently_forbidden`)
  - `sdk_implemented`: **`98`**
  - `LIVE_VERIFIED`: **`74`** (`70` with saved redacted captures in `evidence/LIVE_VERIFIED/`, `4` without)
  - `mock_verified`: **`132`**
- **Safety Policy v2**: `src/minesweeper_sdk/write_policy.py` (`WritePolicyConfig`, `WriteRiskTier`, `WritePolicyDecision`, fail-closed `classify_write_risk()`, `dry_run`, `strict_validation`, sanitized `audit_hook`). All `48` `Administrative` controllers + `DeleteAccountWS` (`49` total) are hard-denied unconditionally.
- **Official CLI (`msw-sdk`) — Option 1 Implemented**:
  - `msw-sdk` (`minesweeper_sdk.cli:main`) is the single official thin operator CLI covering `auth`, `session`, `profile`, and offline `info`/`inspect` commands.
  - Legacy `minesweeper-sdk` (`minesweeper_sdk.__main__:main`) emits a deprecation notice on stderr and remains temporarily for backward compatibility before removal in a future breaking release.
  - `msw-market-agent` keeps zero runtime/import dependency on `minesweeper_sdk.cli` or `minesweeper_sdk.__main__`.
- **PEP 561 typing & provenance**: `src/minesweeper_sdk/py.typed` bundled; `assets/`, `discovery/`, `evidence/`, `protocol/`, `scripts/`, and `docs/reports/` preserved.

## M35–M36 Changes Summary

1. **Quickstart Reconciliation & CI Cleanup**:
   - Fixed `examples/auth/authenticated_quickstart.py` (`import json` top-level, `profile` `None` guard, 3 `UP041` fixes).
   - Removed `--exclude examples/auth/authenticated_quickstart.py` (Ruff) and `--skip examples/auth/authenticated_quickstart.py` (isort) from `.github/workflows/ci.yml`.
   - Updated `.github/workflows/ci.yml` wheel smoke check to verify `msw-sdk --version`, `msw-sdk --help`, `msw-sdk info --json`, and `msw-sdk inspect --json`, while retaining `minesweeper-sdk info --json` and `minesweeper-sdk inspect` as backward-compatibility checks during deprecation.
2. **Version Bump & Documentation Sync**:
   - Bumped `src/minesweeper_sdk/_version.py` from `0.10.0` to `0.11.0`.
   - Consolidated the two `## Unreleased` sections in `CHANGELOG.md` into `## 0.11.0 (2026-12-29)` and replaced stale `ecosystem/COVERAGE_MATRIX.md` references with `discovery/COVERAGE_MATRIX.md`.
   - Updated `README.md` (`254` controllers, build `1064` baseline + `1089` catalog sync, `msw-sdk info`/`inspect`, link to `docs/WRITE_API_ASSESSMENT.md`).
   - Updated `docs/CLI.md`, `docs/QUICKSTART.md`, and `docs/API_REFERENCE.md` with `msw-sdk info`/`inspect`, legacy `minesweeper-sdk` Option 1 deprecation notice, and dynamic metadata catalog APIs.
3. **Build `1089` Language Catalog & Dynamic Metadata Sync (M36)**:
   - Generated `src/minesweeper_sdk/data/profile_metadata_catalog.en-1089.json` (`511` records across 18 entity types) via `scripts/build_profile_metadata_catalog.py`.
   - Added `load_latest_profile_metadata_catalog()`, `parse_locale_messages_js()` (JSON-only, no `eval`), `build_metadata_catalog_from_messages()`, `metadata_sync.py` 3-tier cache (`~/.cache/minesweeper-sdk/metadata/`), `HttpBootstrapClient.fetch_locale_messages_js()`, and `client.metadata_catalog` / `client.refresh_metadata_catalog()`.
   - Preserved `load_profile_metadata_catalog()` default `en-1064` for full backward compatibility.
   - Wired `msw-sdk profile` to live catalog sync and added inventory groups (`Event Items`, `Arena Tickets`, `Talents`); live profile unresolved items dropped from `27` to `1` (`ID: 59`, absent from `en-1089.js`/`index-1089.js`).

## Verification Summary

- `ruff check src/ tests/ examples/`: `All checks passed!` (`exit 0`)
- `isort --check-only src/ tests/ examples/`: `0` errors (`exit 0`)
- `mypy --no-native-parser`: `Success: no issues found in 81 source files` (`exit 0`)
- `validate_repo.py`, `validate_protocol.py`, `validate_runtime.py`: all PASS (`254` controllers)
- `PYTHONPATH=src python3 -m pytest -q`: `494 passed, 1 skipped` (`exit 0`)
- Wheel build & out-of-repo smoke check: `minesweeper_sdk-0.11.0` includes `profile_metadata_catalog.en-1089.json` (`511` records) and passes `msw-sdk` / deprecated `minesweeper-sdk` checks.


## Remaining Technical Debt & Known Limitations

- **Formatting debt**: `ruff format --check` reports pre-existing unformatted files (previously `77 files would be reformatted, 71 files already formatted`); intentionally deferred to avoid noisy formatting-only diffs.
- **4 `LIVE_VERIFIED` controllers without saved redacted captures**: `4/74` remain without saved captures in `evidence/LIVE_VERIFIED/`.
- **5 `side_effect_caution` reads & 2 caution-flag read parameters**: `CheckArenaFinishedWS`, `CheckChampRewardWS`, `CheckEventCompensationWS`, `CheckPvpSeasonRewardWS`, `CheckSeasonRewardWS`, plus `GetTradeDetailDataWS(visit=True)` and `GetNftWS(isUpdate=True)` remain excluded from blind live sweeps and guarded by safe defaults.
- **Legacy `minesweeper-sdk` removal**: scheduled for a future breaking release after the deprecation transition period.
- **Termux mypy native parser**: On Termux Python 3.14, plain `mypy` fails in `ast_serialize.abi3.so` (`PyExc_TypeError`), requiring `--no-native-parser` locally; GitHub Actions on `ubuntu-latest` runs standard `mypy`.
- **Legacy v1 guard**: `src/minesweeper_sdk/roles/server_selection.py` remains as a 23-line deprecation guard raising `ConfigError`.

## Next Milestone

1. Push `feat/m35-cleanup-cli-option1-and-v0110` to `origin` and merge into `main` as `v0.11.0` **before** pushing `msw-market-agent` (`feat/m13-sdk-sync-v0110`).
2. After merge/tag, switch `msw-market-agent/.github/workflows/ci.yml` `SDK_REF` to `main` or the `v0.11.0` tag.
3. Evaluate removal of deprecated legacy `minesweeper-sdk` entrypoint in a future breaking release.
