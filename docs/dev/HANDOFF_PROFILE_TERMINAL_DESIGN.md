# Handoff - Profile Terminal UX & Equipment Rarity Colors (M28)

## Verified repository state
- Repo: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main` (`main...origin/main [ahead 16]` before M28 commit)
- HEAD before M28 commit: `0034a3e refactor(cli): split msw-sdk command architecture`
- Preserved dirty/untracked files (not staged/committed by M28): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`
- No push. No live login/logout/session restore/save. No live RPC/account operations. No real credentials/session tokens/OTP secrets used.

## Scope
M28 only: redesign `msw-sdk profile` human terminal presentation (compact overview + detailed + equipment-focused), add centralized semantic/rarity terminal styling with safe fallbacks, keep CLI thin over existing SDK APIs, preserve JSON/redaction/identity/command behavior, add tests/docs/handoff.

## What changed

### 1) New presentation layer (no duplicated metadata/decoding logic)
- Added `src/minesweeper_sdk/cli/profile_presentation.py`.
- Builds player-oriented view models from existing command payloads and existing resolvers:
  - item/equipment name resolution via `profile_metadata.load_profile_metadata_catalog()` + `resolve_inventory_metadata()` / `classify_inventory_item_id()`
  - encoded equipment structural decode via `equipment_codec.resolve_equipment_item_type()` / `is_probably_encoded_equipment_item_type()`
- Explicit unknowns preserved (`Unknown <kind> (ID: <id>)` / unresolved labels). No fabricated names.
- Equipment semantics safety:
  - shows only evidence-backed fields when present (name/rarity/model code if present in payload, quality, upgrade, boost, estimated price, explicit modifiers when present in payload)
  - decoded equipment prop values are **not** presented as named stats/units (local assets do not evidence stat names/units)
  - no invented formulas for quality/upgrade/gem/final stat calculation

### 2) Compact / detailed / equipment-focused human views
- `profile show` default (`profile.show`) is compact player-oriented overview (identity/progression/performance/gameplay/competition/resources/equipment summary). No raw payload dump in normal human output.
- `profile show --detailed` / `profile --detailed` (`profile_show_detailed`) adds records/wins/bio/additional available details.
- `profile equipment` renders equipped/available equipment-focused lines/cards (rarity tag, model code when available, evidence-backed fields, modifiers when present; `Modifiers: unavailable` when absent).
- `profile inventory` renders name-first grouped inventory/equipment summary (human-focused).
- JSON mode still emits full command `data` envelope and includes `presentation` as a backward-compatible additive field.

### 3) Centralized terminal styling
- Added `src/minesweeper_sdk/cli/terminal.py`.
- Centralized semantic styles + equipment rarity styles; no scattered ANSI codes in command handlers.
- Rarity palette (HEX canonical): Common `#4ADE80`, Rare `#38BDF8`, Unique `#C084FC`, Legendary `#FBBF24`, Perfect `#FB7185`.
- ANSI 256 mapping computed from real xterm 256-color palette (`nearest_ansi256`): Common `78`, Rare `75`, Unique `141`, Legendary `214`, Perfect `204`.
- Truecolor used when enabled/advertised; 256-color fallback when truecolor not advertised.
- Safety/fallbacks: respects `NO_COLOR`, disables ANSI when output is not a TTY (`isatty()`), monochrome remains readable because rarity names/model codes/text labels remain present.
- Narrow terminal handling: width-aware wrapping (`COLUMNS` honored for wrappers/tests), compact label/value lines.

### 4) CLI integration (backward-compatible)
- `src/minesweeper_sdk/cli/parser.py`: added `--detailed` to `profile` and `profile show` (existing commands/flags preserved).
- `src/minesweeper_sdk/cli/commands/profile.py`: attaches `presentation` view model; passes `detailed` for show.
- `src/minesweeper_sdk/cli/output.py`: renders `presentation` for human mode; keeps JSON envelope/redaction path unchanged (`json_ready`).
- `src/minesweeper_sdk/cli/main.py`: small compatibility shim kept module callable after package/submodule import edge (preserves monkeypatch/import expectations used by tests).
- `tests/unit/test_cli_architecture_m27.py`: minimal resilience update for package entrypoint import pattern.

## Verified equipment rarity mapping used
- Verified 5-tier rarity system (from task/reference evidence): Common/Rare/Unique/Legendary/Perfect.
- Model-code prefix mapping used when a model code is present:
  - Common: `CE,CH,CT,CR,CS`
  - Rare: `RE,RH,RT,RR,RS`
  - Unique: `UE,UH,UT,UR,US`
  - Legendary: `LE,LH,LT,LR,LS`
  - Perfect: `PE,PH,PT,PR,PS`
- Unknown prefixes are not force-mapped to a known rarity.

## Tests / validation run
Commands run:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
```

Results:
- Targeted CLI/profile tests: `46 passed`
- Full suite: `321 passed, 1 skipped`
- Compileall: pass
- Ruff (touched CLI/tests): `All checks passed!`

## Files changed for M28 (intended)
- `src/minesweeper_sdk/cli/profile_presentation.py` (new)
- `src/minesweeper_sdk/cli/terminal.py` (new)
- `src/minesweeper_sdk/cli/commands/profile.py`
- `src/minesweeper_sdk/cli/output.py`
- `src/minesweeper_sdk/cli/parser.py`
- `src/minesweeper_sdk/cli/main.py`
- `tests/unit/test_cli_msw_sdk.py`
- `tests/unit/test_cli_architecture_m27.py`
- `tests/unit/test_cli_profile_presentation_m28.py` (new)
- `docs/CLI.md`
- `docs/dev/HANDOFF_PROFILE_TERMINAL_DESIGN.md` (this handoff)

## Remaining gaps / safe next steps
- Profile/equipment presentation is constrained by available payload fields; model codes/modifiers/boost/price are shown only when present in API payloads. Current SDK equipment snapshots may not include full tooltip-style model codes/modifier breakdowns.
- Decoded equipment prop stat names/units remain unresolved by local evidence; human output intentionally avoids guessing them.
- No new remote live-verification performed (local-only milestone). If future live evidence is captured, store only redacted fixtures and update evidence boundaries.
- M29+ (if requested): consider richer section-specific formatters only when backed by verified payload schemas.
