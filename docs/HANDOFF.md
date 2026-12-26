# Handoff — `msw-online-sdk` Codebase Cleanup Milestone

## Verified Architecture

`minesweeper-sdk` (`src/minesweeper_sdk/`) is the authoritative async Python 3.14 protocol and domain SDK for `minesweeper.online`.

- **Core client & transport**: `MinesweeperClient` (`src/minesweeper_sdk/client.py`), HTTP bootstrap (`transport/http.py`), Engine.IO v4 / Socket.IO v5 WebSocket transport (`transport/engineio.py`, `transport/socketio.py`, `transport/websocket.py`), role connection management (`roles/`), RPC correlation/dispatch/registry (`rpc/`), and typed push events (`events/`).
- **Domain services (`domains/`)**: 15 read-oriented/domain facades (`account`, `arena`, `championship`, `chat`, `equipment`, `events`, `gameplay`, `help`, `leaderboards`, `marketplace`, `multiplayer`, `player`, `quests`, `servers`, `shop`) backed by the 250-controller protocol catalog (`_protocol_data/protocol/controllers/*.json` and `protocol/`).
- **Auth & server selection**: `auth/` (`AuthorizationManager`, explicit opt-in 0600 session persistence, 2FA/post-2FA recovery) and `server_selection.py` (`GameServerCatalog`, `RoleEndpointResolver`, `ServerSelectionPolicy`, no automatic failover).
- **Metadata, codecs & evidence**: `profile_metadata.py`, `equipment_codec.py`, `profile_integration.py`, `evidence_pipeline/`, and `inspection/protocol_inspector.py`.
- **CLI architecture (API-first + thin CLIs)**:
  - `msw-sdk` (`minesweeper_sdk.cli:main`): official thin CLI over SDK APIs (`auth`, `session`, `profile`) with structured JSON envelope, redaction, explicit session actions, and name-first terminal rendering.
  - `minesweeper-sdk` (`minesweeper_sdk.__main__:main`): preserved backward-compatible CLI & offline protocol inspector (`info`, `inspect`, legacy read commands), verified by unit tests and `.github/workflows/ci.yml`.
- **Preserved assets**: `assets/`, `discovery/`, `evidence/`, `protocol/`, `scripts/`, and `docs/reports/` are preserved untouched for provenance and reproducibility.

## Branch & Git State

- **Cleanup branch**: `chore/sdk-codebase-cleanup` (branched cleanly from upstream `main` at `dac1170bcdf0b64fa016c6b5888bc16cebfb9d68`).
- **Upstream `main`**: unchanged at `dac1170bcdf0b64fa016c6b5888bc16cebfb9d68`.
- **Pre-existing uncommitted local files (intentionally preserved untouched and unstaged)**:
  - Modified: `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`
  - Untracked: `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `output.txt` (now ignored in `.gitignore` to prevent accidental commit of personal profile output)

## Cleanup Summary

1. **Packaging & PEP 561 typing**:
   - Added `src/minesweeper_sdk/py.typed` and declared `"py.typed"` in `[tool.setuptools.package-data]` so downstream consumers (such as `msw-market-agent`) receive type information.
   - Added explicit `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.ruff.lint.isort]`, and `[tool.isort]` (`profile = "black"`, `combine_as_imports = true`) configuration to `pyproject.toml`, plus `ruff` and `isort` in `[project.optional-dependencies].dev`.
2. **Deduplication & maintainability**:
   - Extracted `_PayloadMappingMixin` in `src/minesweeper_sdk/models.py` to replace six duplicated copies of dict-like compatibility methods across snapshot dataclasses (`EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`, `MercySystemSnapshot`, `TalentPointsTableSnapshot`), preserving both dict equality and instance value equality and avoiding overwriting explicit `raw_payload={}`.
   - Consolidated duplicate `_main_module()` / `_client_class()` lookup helpers from `cli/commands/auth.py` and `cli/commands/session.py` into `cli/context.py`.
3. **Strict typing (`mypy`)**:
   - Resolved all 117 `mypy --no-native-parser` errors across 18 source files (`src/minesweeper_sdk/`) down to **0 errors across 78 source files** (`models.py`, `client.py`, `cli/profile_presentation.py`, `cli/terminal.py`, `cli/context.py`, `cli/main.py`, `cli/commands/*`, `roles/connection.py`, `roles/manager.py`, `domains/servers.py`, `auth/authorization.py`, `server_selection.py`, `profile_metadata.py`, `evidence_pipeline/*`).
4. **Lint & import hygiene**:
   - Resolved unused imports/variables, import ordering, union ordering (`None` last), `StrEnum` modernization, `contextlib.suppress` cleanup, and test assertion hygiene across `src/`, `tests/`, and `examples/` (excluding the pre-existing dirty `examples/auth/authenticated_quickstart.py`).
5. **Safety**:
   - Added `output.txt` to `.gitignore` to prevent accidental staging of local profile dumps.

## Important Architectural Decisions

- **SDK/Agent boundary**: The SDK remains the sole authoritative protocol, transport, schema, and domain implementation. Offline controller catalog inspection is available directly through the public API (`MinesweeperClient(ClientConfig(...)).controllers.list_all()`), eliminating any need for downstream consumers to import private SDK modules.
- **CLI retention**: Both `msw-sdk` (primary official CLI) and `minesweeper-sdk` (backward-compatible legacy/offline inspector CLI) are retained because both have active test suites, documentation, and CI verification. Both remain thin layers over the API-first SDK.
- **No mass reformatting**: Existing untouched files were not bulk-reformatted to keep cleanup diffs minimal, auditable, and low-risk.

## Verification Results

- **Ruff lint** (`ruff check --exclude examples/auth/authenticated_quickstart.py src/ tests/ examples/`): **0 errors**, exit `0` (`All checks passed!`).
- **Ruff format check** (`ruff format --check --exclude examples/auth/authenticated_quickstart.py src/ tests/ examples/`): `77 files would be reformatted, 71 files already formatted`, exit `1` (mass formatting intentionally deferred).
- **isort check** (`isort --check-only --skip examples/auth/authenticated_quickstart.py src/ tests/ examples/`): **0 errors** (`Skipped 1 files`), exit `0`.
- **mypy** (`mypy --no-native-parser`): **Success: no issues found in 78 source files**, exit `0` (plain `mypy` on Termux Python 3.14 fails inside `ast_serialize.abi3.so` missing symbol `PyExc_TypeError`, so `--no-native-parser` is required on this host).
- **pytest** (`PYTHONPATH=src python -m pytest -q`): **343 passed, 1 skipped**, exit `0` (the 1 skipped test is the opt-in live auth test `tests/integration/test_auth_live_optin.py`).
- **Repository & protocol validators**:
  - `scripts/validate_repo.py`: PASS, exit `0`.
  - `scripts/validate_protocol.py`: PASS, exit `0` (250 controllers verified).
  - `scripts/validate_runtime.py`: PASS, exit `0`.
- **Packaging build** (`python -m build --no-isolation`): exit `0`; built wheel contains 339 files including `py.typed`, all 250 bundled controller JSON files, and `profile_metadata_catalog.en-1064.json`.
- **Independent review**: Reviewed by Gemini Helium (High); all High findings (`_PayloadMappingMixin.__eq__` instance equality, `output.txt` in `.gitignore`) and Medium findings (`raw_payload={}` preservation) were resolved and verified with tests.

## Known Limitations & Remaining Issues

- `ruff format --check` reports 77 pre-existing files not formatted to Ruff's default formatter style; intentionally left untouched to avoid noisy formatting-only diffs.
- `README.md` intro references client build `1064` for static reconnaissance assets while runtime default `CLIENT_BUILD_VERSION` in `config.py` is `1069` (with homepage auto-discovery enabled by default).
- `src/minesweeper_sdk/roles/server_selection.py` remains as a 23-line deprecation guard raising `ConfigError` for removed v1 failover classes.
- `mypy` default native parser (`ast_serialize.abi3.so`) has a Termux Python 3.14 ABI issue; CI on Linux/standard CPython runs standard `mypy`.

## Next Milestone

- Review and merge `chore/sdk-codebase-cleanup` into `main` via Pull Request after reconciling or committing the user's pre-existing local M25/quickstart working-tree files.
- Consider adding `mypy` and `isort --check-only` steps to `.github/workflows/ci.yml` once merged.
