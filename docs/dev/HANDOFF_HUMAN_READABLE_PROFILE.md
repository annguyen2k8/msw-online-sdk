# Handoff - Human-readable Profile Presentation (M26)

## Verified repository state
- Repo: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- Baseline before M26: `cc4811a fix(cli): resolve profile identity from session`
- Dirty/untracked files preserved (not staged/committed by M26): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`
- No push. No live login/logout/session restore/save. No live account operations. No real credentials/session tokens/OTP secrets used.

## Scope
M26 only: make `msw-sdk profile` human output name-first and grouped/readable, using existing metadata/codec/integration sources only. No command-surface expansion, no generic RPC CLI, no trading/mutation/state-changing commands, no SDK profile schema changes, no M27 refactor.

## What changed

### Human profile presentation (name-first)
- `src/minesweeper_sdk/cli/main.py`
  - Added profile-aware human rendering for `profile show` and `profile inventory` (`_emit_human_profile_aware`).
  - `profile show` human output now prints:
    - `Profile (name-first summary)`
    - `Context` (identity/session source fields already returned by command)
    - grouped sections when data exists: `Identity`, `General Statistics`, `Wins Breakdown`, `Mastery`, `Win Streaks`, `Arena`, `Records`, `Equipped Items`, plus inventory groups (`Gems`, `Resources`, `Equipment Parts`, `Arena Coins`, `Equipment Items`, `Other Items`, `Boosts (raw values)`).
  - `profile inventory` human output now prints name-first item/equipment lines with quantities/attributes and explicit unknown labels.
  - Human output includes `Raw details (redacted):` after the summary for transparency/backward visibility; redaction still flows through `_json_ready()`.

### Name resolution (existing sources only, no fabrication)
- Uses existing local static-evidence sources only:
  - `minesweeper_sdk.profile_metadata.load_profile_metadata_catalog()` / `resolve_inventory_metadata()` / `classify_inventory_item_id()` (bundled build-1064 catalog).
  - `minesweeper_sdk.equipment_codec.resolve_equipment_item_type()` / `is_probably_encoded_equipment_item_type()` (build-1064 observed/static-derived decoder).
- No new network calls, no guessed names, no schema changes.
- Resolved items render as `Name xN (attributes...) [id: ...]`.
- Unresolved/unknown items render as `Unknown <kind> (ID: <id>)` (never raw numeric ID as the name; never fabricated).
- Equipment decode attributes shown when available from existing decoder/catalog: rarity/type name, quality, upgrade, perfect level, gem name (or explicit unknown gem label).
- Resolver failures/catalog load failures degrade safely to explicit unknown labels; CLI does not crash.

### JSON contract / redaction
- JSON output path unchanged (`_json_ready(...)` on command data envelope) so raw IDs/provenance/raw payload fields remain present and machine-compatible.
- No display-only mutation of profile JSON schema.
- Sensitive-key redaction remains centralized in `_json_ready()` and applies to nested raw payload in both JSON and human raw-details output.

### Docs/tests
- `docs/CLI.md` updated to document name-first human profile summaries and unchanged JSON/raw-field/redaction behavior.
- `tests/unit/test_cli_msw_sdk.py` extended with:
  - name-first grouped human profile rendering assertions
  - unknown/unresolved no-fabrication assertions (`Unknown ... (ID: ...)`, no invented names)
  - JSON raw ID/provenance-preservation + redaction regression
  - inventory human name-first rendering
  - existing M22-M24 CLI regressions kept passing

## Evidence boundaries (explicit)
- Metadata names come from bundled static catalog (`profile_metadata_catalog.en-1064.json`, build 1064, en) with recorded provenance.
- Equipment itemType decoding is build-1064 static-code-observed via `equipment_codec` (not runtime-verified against live fixtures in repo). Human output uses it only as structural/name resolution evidence; raw IDs remain visible.
- IDs without catalog/decoder support are reported as unknown/unresolved; no fabrication.
- Ambiguous/generic context is handled conservatively by existing metadata/codec APIs; this CLI presentation does not invent missing semantics.

## Validation

Commands run:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py
PYTHONPATH=src python -m pytest -q
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py
python -m build --wheel --sdist --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-build
# temp venv smoke:
.../bin/python -m pip install -q .../minesweeper_sdk-0.10.0-py3-none-any.whl
.../bin/msw-sdk --version
.../bin/msw-sdk --help
.../bin/python -m minesweeper_sdk --help
.../bin/python -m minesweeper_sdk info --json
```

Results:
- CLI tests: `29 passed`
- Full tests: `306 passed, 1 skipped`
- Compileall: pass
- Ruff: `All checks passed!`
- Packaging smoke: wheel/sdist built; installed wheel smoke passed (`msw-sdk --version/--help`, legacy `python -m minesweeper_sdk --help`, legacy `info --json`)

## Files changed for M26
- `src/minesweeper_sdk/cli/main.py`
- `tests/unit/test_cli_msw_sdk.py`
- `docs/CLI.md`
- `docs/dev/HANDOFF_HUMAN_READABLE_PROFILE.md`

## Remaining gaps / next safe step
- Human profile is now name-first/grouped for current `profile show`/`inventory` payload shapes, but still uses a local presentation layer in `cli/main.py` (M27 refactor candidate).
- Category grouping is based on known static ID classes/catalog categories; unmapped IDs remain explicit unknowns.
- No new read-only commands were added (`players`/`leaderboards`/`servers`/account diagnostics remain SDK/Python or legacy-only where applicable) per M26 scope; M28 can expose selected safe read-only commands after M27 cleanup.
- `profile equipment`/`profile talents` still use generic human rendering (not yet specialized name-first grouping).
