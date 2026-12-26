# Handoff — `msw-online-sdk` Integration Readiness & Codebase Cleanup

## Verified Baseline & Branch State

- **Repository**: `msw-online-sdk` (`https://github.com/annguyen2k8/msw-online-sdk.git`)
- **Upstream `main`**: `dac1170bcdf0b64fa016c6b5888bc16cebfb9d68` (unchanged; **not merged** pending review and CLI architecture decision)
- **Integration / cleanup branch**: `chore/sdk-codebase-cleanup`
  - Verified cleanup baseline commit: `6a6cd45` (`chore: clean up SDK codebase, add py.typed, fix strict mypy and lint issues`)
  - Phase A integration-readiness additions on `chore/sdk-codebase-cleanup`: `.github/workflows/ci.yml` (`isort --check-only`, `mypy`, `msw-sdk` wheel smoke check) and updated `docs/HANDOFF.md`
  - **PR status**: Reviewable Pull Request opened against `main`; intentionally not merged until reviewed and the CLI decision is confirmed.
- **Preserved pre-existing local dirty M25/quickstart files (intentionally untouched, unstaged, and excluded from all commits)**:
  - Modified:
    - `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`
    - `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`
    - `examples/auth/authenticated_quickstart.py`
  - Untracked:
    - `docs/dev/CLI_CAPABILITY_MATRIX.md`
    - `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`
  - Ignored local dump: `output.txt` (ignored via `.gitignore`)

## Verified Architecture

`minesweeper-sdk` (`src/minesweeper_sdk/`) is the authoritative async Python `>=3.14` protocol and domain SDK for `minesweeper.online`.

- **Core client & transport**: `MinesweeperClient` (`src/minesweeper_sdk/client.py`), HTTP bootstrap (`transport/http.py`), Engine.IO v4 / Socket.IO v5 WebSocket transport (`transport/engineio.py`, `transport/socketio.py`, `transport/websocket.py`), role connection management (`roles/`), RPC correlation/dispatch/registry (`rpc/`), and typed push events (`events/`).
- **Domain services (`domains/`)**: 15 read-oriented/domain facades (`account`, `arena`, `championship`, `chat`, `equipment`, `events`, `gameplay`, `help`, `leaderboards`, `marketplace`, `multiplayer`, `player`, `quests`, `servers`, `shop`) backed by the 250-controller protocol catalog (`_protocol_data/protocol/controllers/*.json` and `protocol/`).
- **Auth & server selection**: `auth/` (`AuthorizationManager`, explicit opt-in `0600` session persistence, 2FA/post-2FA recovery) and `server_selection.py` (`GameServerCatalog`, `RoleEndpointResolver`, `ServerSelectionPolicy`, no automatic failover).
- **Metadata, codecs & evidence**: `profile_metadata.py`, `equipment_codec.py`, `profile_integration.py`, `evidence_pipeline/`, and `inspection/protocol_inspector.py`.
- **PEP 561 typing**: `src/minesweeper_sdk/py.typed` bundled in wheel metadata for downstream consumers (`msw-market-agent`).
- **Preserved provenance assets**: `assets/`, `discovery/`, `evidence/`, `protocol/`, `scripts/`, and `docs/reports/` remain untouched.

## CLI Architecture Decision Status (UNRESOLVED — EXPLICIT DECISION REQUIRED)

### Discrepancy Recorded
- **Current repository state**: Retains two console entrypoints in `pyproject.toml`:
  - `msw-sdk = "minesweeper_sdk.cli:main"` — official thin CLI (`src/minesweeper_sdk/cli/`, 12 files / ~2,916 LOC) covering `auth`, `session`, and `profile` commands, actively developed through M22–M30 with 3 unit test suites (`test_cli_msw_sdk.py`, `test_cli_profile_presentation_m28.py`, `test_cli_architecture_m27.py`, ~1,829 LOC), `docs/CLI.md`, and user-owned dirty M25 CLI audit/UX docs.
  - `minesweeper-sdk = "minesweeper_sdk.__main__:main"` — legacy CLI & offline protocol inspector (`src/minesweeper_sdk/__main__.py`, 249 LOC), tested by `test_v080_dx_and_cli.py` (137 LOC) and `test_sdk_codecs_and_schemas.py`, and executed in `.github/workflows/ci.yml` (`minesweeper-sdk info --json`, `minesweeper-sdk inspect`).
- **Earlier project direction**: Requested removing CLI functionality from `msw-online-sdk` to focus purely on the Python SDK API and MCP Market (`msw-market-agent`). No commit, ADR, or documentation in `msw-online-sdk` records an approved removal decision.

### Dependency & Integration Impact
- **`msw-market-agent` dependency**: **Zero runtime or import dependency** on `minesweeper_sdk.cli` or `minesweeper_sdk.__main__`. The Agent imports only public SDK Python APIs (`ClientConfig`, `MinesweeperClient`, `MinesweeperClient.from_session_file`, `client.controllers.list_all()`, domain services/dataclasses, and exceptions).
- **Operational coupling**: Because `msw-market-agent` is strictly read-only and never performs login/2FA or writes `~/.config/minesweeper-sdk/session.json`, operators currently rely on SDK auth tools (`msw-sdk auth login --save-session` or `examples/auth/authenticated_quickstart.py`) to create the session file externally.

### Action Taken & Evidence-Based Recommendation
- **Action in this work package**: Both `msw-sdk` and `minesweeper-sdk` are **retained untouched** (no CLI removal without explicit authorization). `msw-market-agent` M12 proceeds unblocked because it does not depend on either CLI entrypoint.
- **Recommended decision options for the project owner**:
  1. **Option 1 (Recommended if interactive operator auth/profile CLI remains useful)**: Keep `msw-sdk` as a thin built-in (or optional) operator CLI for explicit auth/session creation and read-only profile queries, and deprecate/fold legacy `minesweeper-sdk` (`info`/`inspect`) into `msw-sdk` in a follow-up minor/major release.
  2. **Option 2 (Strict pure-SDK library)**: Extract `src/minesweeper_sdk/cli/` (~2,916 LOC) and `src/minesweeper_sdk/__main__.py` (249 LOC) into a separate `msw-cli` repository/package (or remove them in a dedicated breaking-change PR) **after** reconciling the user's uncommitted M25 CLI docs and confirming the supported operator auth/session creation workflow.

## Phase A Changes Summary

1. **SDK Integration Verification**:
   - Verified full diff `main..chore/sdk-codebase-cleanup` (88 files in `6a6cd45`; zero user-owned dirty files included).
   - Verified public SDK APIs consumed by `msw-market-agent` (`ClientConfig`, `MinesweeperClient`, `controllers.list_all()`, `MarketplaceService` dataclasses `EconomyOverview`, `TablePage`, `MarketPrice`, `EstimatedPrice`, primitive `check_*` return types, `WalletSummary`, `UserItemsInventory`, `EquipmentSnapshot`, and typed exceptions).
2. **CI Quality Gates (`.github/workflows/ci.yml`)**:
   - Added `isort --check-only src/ tests/ examples/` and `mypy` steps on Python 3.14 alongside existing `ruff check src/ tests/ examples/`.
   - Removed redundant extra `ruff` argument from `pip install -e ".[dev]"` (already declared in `[project.optional-dependencies].dev`).
   - Added `msw-sdk --version` and `msw-sdk --help` smoke checks to the out-of-repo wheel verification step alongside `minesweeper-sdk`.
   - Preserved existing Ruff lint policy and did **not** bulk-format untouched files.

## Verification Results

All checks executed on `chore/sdk-codebase-cleanup` (excluding the pre-existing dirty `examples/auth/authenticated_quickstart.py` where local uncommitted edits exist):

| Gate | Command | Result | Exit |
|---|---|---|---:|
| Ruff lint | `ruff check --exclude examples/auth/authenticated_quickstart.py src/ tests/ examples/` | `All checks passed!` (0 errors) | `0` |
| Ruff format check | `ruff format --check --exclude examples/auth/authenticated_quickstart.py src/ tests/ examples/` | `77 files would be reformatted, 71 files already formatted` (intentionally deferred) | `1` |
| isort check | `isort --check-only --skip examples/auth/authenticated_quickstart.py src/ tests/ examples/` | 0 errors (`Skipped 1 files`) | `0` |
| mypy | `mypy --no-native-parser` | `Success: no issues found in 78 source files` | `0` |
| pytest | `PYTHONPATH=src python3 -m pytest -q` | `343 passed, 1 skipped` (opt-in live auth test) | `0` |
| Repo validator | `python3 scripts/validate_repo.py` | PASS (29 Markdown, 8 JSON) | `0` |
| Protocol validator | `python3 scripts/validate_protocol.py` | PASS (250 controllers verified) | `0` |
| Runtime validator | `python3 scripts/validate_runtime.py` | PASS | `0` |
| Package build | `python3 -m build --no-isolation` | Built `minesweeper_sdk-0.10.0.tar.gz` & `.whl` | `0` |

## Remaining Technical Debt & Known Limitations

- **Formatting debt**: `ruff format --check` reports 77 pre-existing files not matching Ruff's formatter style; intentionally preserved to avoid noisy formatting-only diffs.
- **CLI architecture decision**: Pending explicit approval (Option 1 vs Option 2 above).
- **Pre-existing dirty working tree**: 5 local M25/quickstart files remain uncommitted in the user's working directory and must be reconciled by the user before switching branches or performing destructive git operations.
- **Minor SDK edge cases noted in independent review (deferred to next SDK milestone)**:
  - `MarketplaceService.get_market_price()` / `get_estimated_price()` coerce JSON `"itemType": null` via `str(p.get("itemType", item_type))` -> `"None"`; should guard `is None`.
  - A few `isinstance(..., (int, float))` checks in `domains/account.py`, `domains/leaderboards.py`, `auth/session.py`, and `auth/post_2fa.py` do not exclude `bool`.
- **Termux mypy native parser**: On Termux Python 3.14, plain `mypy` fails in `ast_serialize.abi3.so` (`PyExc_TypeError`), requiring `--no-native-parser` locally; GitHub Actions on `ubuntu-latest` runs standard `mypy`.
- **Legacy v1 guard**: `src/minesweeper_sdk/roles/server_selection.py` remains as a 23-line deprecation guard raising `ConfigError`.

## Next Milestone

1. Project owner reviews the PR for `chore/sdk-codebase-cleanup` and decides on CLI direction (Option 1 vs Option 2).
2. Reconcile or commit the 5 local M25/quickstart working-tree files.
3. Merge `chore/sdk-codebase-cleanup` into `main` (and tag a release, e.g. `v0.10.1`), then update `msw-market-agent`'s `.github/workflows/ci.yml` `SDK_REF` to track `main` or the release tag.
4. Address minor SDK edge cases (`null` `itemType` guard and `bool` exclusion on numeric checks).
