# Handoff - CLI Architecture Refactor (M27)

## Verified repository state
- Repo (git root): `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M27: `2512606 feat(cli): add name-first profile summaries`
- Recent commits before M27: `2512606` (M26), `cc4811a` (M24), `da9fae7` (M23), `7ce69f8` (M22), `464db6f`
- Dirty/untracked files present before M27 and preserved (not staged/committed): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`
- No push. No live login/logout/session restore/save. No live account operations. No state-changing/trading/mutation RPC commands.

## Scope
M27 refactor only: split `msw-sdk` CLI internals into command/parser/output/context/errors modules while preserving behavior/output/contracts from M22-M26. No new commands, no public SDK API changes, no metadata mapping/presentation semantic changes.

## Module boundaries / dependency flow

### New/updated modules
- `src/minesweeper_sdk/cli/main.py`
  - Thin entrypoint/dispatcher only.
  - Owns `DEFAULT_SESSION_FILE` + compatibility exports (`EXIT_*`, `CLIError`, `MinesweeperClient`, `build_parser`, `main`) used by existing tests/imports/monkeypatch points.
  - Preserves `main(argv)` behavior: argparse usage exit-code preservation, no-arg help (exit 0), `--json` no-command structured usage error (exit 2), debug config, dispatch, exception-to-envelope mapping, no stack traces by default.
- `src/minesweeper_sdk/cli/parser.py`
  - `build_parser()` and argparse tree/flags/defaults/help text (same command names/args/defaults).
  - Reads default session path via `context.default_session_file_value()` (lazy) so monkeypatched `cli.main.DEFAULT_SESSION_FILE` remains effective.
- `src/minesweeper_sdk/cli/errors.py`
  - `CLIError`, exit-code constants, `map_exception()` (same codes/messages/categories).
- `src/minesweeper_sdk/cli/context.py`
  - Shared non-command helpers: path/session resolution, debug config, sensitive-key redaction (`json_ready`), session metadata payload helpers, profile identity resolution helpers, and `with_client()` SDK lifecycle wrapper.
  - Lazy `cli.main` lookup preserves test monkeypatch points for `MinesweeperClient` and `DEFAULT_SESSION_FILE` (including `python -m minesweeper_sdk.cli.main` execution context).
- `src/minesweeper_sdk/cli/output.py`
  - JSON envelope emission + human rendering.
  - Preserves M26 name-first profile summary/grouping for `profile show` and `profile inventory`, unknown `Unknown <kind> (ID: ...)` labels, equipment/gem/attribute rendering, and raw redacted details.
  - Redaction remains centralized via `context.json_ready()`.
- `src/minesweeper_sdk/cli/commands/auth.py`
  - `cmd_auth_login/status/logout` (same SDK calls, prompts, explicit session save behavior, 2FA handling, redaction-safe outputs).
- `src/minesweeper_sdk/cli/commands/session.py`
  - `cmd_session_save/restore/inspect` (same local/network behavior and safety rules).
- `src/minesweeper_sdk/cli/commands/profile.py`
  - `cmd_profile_show/inventory/equipment/talents` with preserved M24 identity resolution priority and explicit missing-identity errors.
- `src/minesweeper_sdk/cli/commands/__init__.py`
  - package marker.

### Dependency flow (acyclic)
- `__main__.py` -> `main.main()`
- `main.py` -> `parser`, `commands.*`, `context.configure_debug`, `errors.*`, `output.emit_*`
- `parser.py` -> `context.default_session_file_value()` (lazy)
- `commands/*` -> `context`, `errors` (+ SDK/auth/config exceptions as needed)
- `context.py` -> `errors` constants/types + SDK auth persistence; lazy runtime lookup of `cli.main` for patchable `MinesweeperClient`/`DEFAULT_SESSION_FILE`
- `output.py` -> `context.json_ready()` (+ lazy metadata/codec imports inside renderer for best-effort name resolution)

No command module imports another command module. No circular imports observed (covered by import smoke test).

## Behavior-preservation notes (M22-M26)
- Preserved command names/args/defaults/exit codes and JSON envelope/error shape.
- Preserved no-arg help (exit 0) and `--json` no-command usage error (exit 2).
- Preserved M24 profile identity resolution: explicit `--user-id` > explicit `--session-file` > default session file only when present/allowed; no identity guessing; no auto-login/restore/save.
- Preserved M26 human profile presentation: name-first grouped summary, equipment/gem/attribute rendering, explicit `Unknown <kind> (ID: ...)` for unresolved/unknown IDs, raw redacted details section, and JSON raw/provenance field preservation.
- Preserved redaction for sensitive keys in JSON and human output.
- Legacy entrypoint remains available (`python -m minesweeper_sdk ...`).

## Tests / validation

Commands run:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_msw_sdk.py
PYTHONPATH=src python -m pytest -q
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py
python -m build --wheel --sdist --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-build
# temp venv smoke (wheel install):
.../bin/msw-sdk --version
.../bin/msw-sdk --help
.../bin/msw-sdk profile --help
.../bin/python -m minesweeper_sdk --help
.../bin/python -m minesweeper_sdk.cli --help
.../bin/python -m minesweeper_sdk info --json
```

Results:
- CLI unit tests: `29 passed`
- Architecture + CLI tests: `33 passed`
- Full pytest: `306 passed, 1 skipped` (baseline unchanged)
- Ruff: `All checks passed!`
- Compileall: pass
- Packaging/smoke: wheel+sdist built; installed wheel smoke passed for `msw-sdk` and legacy/module entrypoints.

## Behavior/output comparison (before vs after refactor)
Captured baseline outputs before refactor and reran the same fixture-driven CLI cases after refactor (same fake SDK responses; no live network/account operations). Compared JSON/text outputs and exit codes for:
- no-arg help
- `--json` no-command usage error
- `profile --user-id ...` human + JSON
- `profile inventory ...` human + JSON
- `profile equipment --json`
- `profile talents --json`
- unknown/unresolved profile human rendering (M26 case)
- missing session inspect JSON error

Result: **no behavioral/output differences** observed in compared cases.

## Files changed for M27
- `src/minesweeper_sdk/cli/main.py` (thin dispatcher + compat exports)
- `src/minesweeper_sdk/cli/parser.py`
- `src/minesweeper_sdk/cli/output.py`
- `src/minesweeper_sdk/cli/context.py`
- `src/minesweeper_sdk/cli/errors.py`
- `src/minesweeper_sdk/cli/commands/__init__.py`
- `src/minesweeper_sdk/cli/commands/auth.py`
- `src/minesweeper_sdk/cli/commands/session.py`
- `src/minesweeper_sdk/cli/commands/profile.py`
- `tests/unit/test_cli_architecture_m27.py`
- `docs/dev/HANDOFF_CLI_ARCHITECTURE_REFACTOR.md`

## Next safe step (M28, not started)
- Add selected safe read-only CLI commands (per capability audit) on top of the new module structure (e.g. players/leaderboards/server info), preserving explicit network boundaries and redaction/JSON contracts. No state-changing/trading commands.
