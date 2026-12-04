# Handoff: Official Minesweeper SDK CLI

## Verified repository state
- Repo: `/data/data/com.termux/files/home/msw-online-sdk` (git root same)
- Branch: `main`
- HEAD before this CLI milestone commit: `464db6f chore(profile): stabilize profile API and documentation`
- Preexisting dirty file preserved (not staged): `M examples/auth/authenticated_quickstart.py`
- No push. No live account operations. No real credentials/sessions used in tests.

## Goal / scope
Add an official CLI for `minesweeper-sdk` with stable command structure, JSON automation output, and strict session-safety behavior. The CLI is a thin layer over existing SDK APIs; it does not duplicate auth/transport/profile business logic.

## Architecture

New package:
- `src/minesweeper_sdk/cli/__init__.py` — exports `main`.
- `src/minesweeper_sdk/cli/__main__.py` — `python -m minesweeper_sdk.cli` entry.
- `src/minesweeper_sdk/cli/main.py` — argparse command tree, command handlers, JSON/human output, exit-code mapping, redaction safeguard.

Design choices:
- Uses `MinesweeperClient`, `load_session_file`, SDK auth methods, and existing domain services.
- Local-only commands (`session inspect`, default `auth status` without `--live`) do not construct network clients.
- Network commands are explicit (`auth login`, `auth status --live`, `session restore`, `auth logout`, profile commands).
- No legacy command tree removed; existing `python -m minesweeper_sdk inspect` remains.

## Public CLI contract

Entry points:
- `msw-sdk = minesweeper_sdk.cli:main` (new official executable)
- `minesweeper-sdk = minesweeper_sdk.__main__:main` (legacy inspector entry point retained)

Commands:
- `msw-sdk --help`
- `msw-sdk --version`
- `msw-sdk auth login [--username USER] [--password-stdin] [--otp-code CODE] [--save-session] [--session-file PATH] [--overwrite-session] [--json]`
- `msw-sdk auth status [--session-file PATH] [--live] [--connect-role ROLE] [--json]`
- `msw-sdk auth logout [--session-file PATH] [--delete-session-file] [--json]`
- `msw-sdk session save <source|--source PATH> [--session-file PATH] [--overwrite-session] [--json]`
- `msw-sdk session restore [--session-file PATH] [--connect ROLE] [--json]`
- `msw-sdk session inspect [PATH] [--session-file PATH] [--live] [--connect ROLE] [--json]`
- `msw-sdk profile [show] [--user-id ID] [--session-file PATH] [--json]`
- `msw-sdk profile inventory [--user-id ID] [--session-file PATH] [--json]`
- `msw-sdk profile equipment [--session-file PATH] [--json]`
- `msw-sdk profile talents [--session-file PATH] [--json]`

## Session behavior and security guarantees

- Default session path: `~/.config/minesweeper-sdk/session.json`.
- No auto-login / auto-restore / auto-save / auto-logout.
- `auth login` saves only with explicit `--save-session`; refuses overwrite unless `--overwrite-session`.
- `session save` validates source with SDK `load_session_file()` and writes target via SDK `save_session_file()` (0600 permissions). No overwrite unless explicit.
- `session inspect` reports metadata only (`exists`, `format_valid`, `has_session_token`, `device_id_present`) and never token values.
- `auth status` is local by default; `--live` explicitly restores/verifies over network.
- `auth logout` attempts explicit remote logout and local memory wipe; `--delete-session-file` deletes local file only when requested.
- Password prompt uses `getpass` (hidden). `--password-stdin` is explicit opt-in for non-interactive environments.
- OTP is never echoed; non-interactive 2FA requires explicit `--otp-code` (operator-provided) when needed.
- JSON/human output includes a redaction safeguard for sensitive key names (`token`, `password`, `secret`, `otp`, `cookie`, `authorization`, `credential`, `ticket`).
- No stack traces by default; `--debug` enables sanitized logging to stderr.

## JSON schema and exit codes

Success envelope:
```json
{"ok": true, "command": "profile.show", "data": {...}}
```

Error envelope:
```json
{"ok": false, "command": "auth.status", "error": {"code": "session_not_found", "message": "...", "exit_code": 5, "details": {...optional...}}}
```

Exit codes:
- `0` success
- `1` generic/runtime error
- `2` usage/input/validation
- `3` auth/session error
- `4` network/transport/protocol error
- `5` not found
- `130` interrupted

## SDK APIs reused

- Auth/session: `MinesweeperClient`, `MinesweeperClient.from_session_file()`, `client.auth.login()`, `client.auth.complete_2fa()`, `client.auth.save_session()`, `client.auth.restore_session()`, `client.auth.get_session_info()`, `client.auth.logout()`, `client.authorize()`, `client.connect_role()`.
- Session persistence: `load_session_file()`, `save_session_file()` (SDK validation + 0600 permissions).
- Profile/read APIs: `client.player.get_profile()`, `client.equipment.get_user_items()`, `client.equipment.get_equipment_data()`, `client.equipment.get_talents_data()`.
- Exceptions mapped: `AuthorizationError`, `SessionExpiredError`, `TwoFactorRequiredError`, `ConfigError`, `ValidationError`, `MinesweeperSDKError`.

## Tests / validation

Added:
- `tests/unit/test_cli_msw_sdk.py` (mocked; no real network/credentials)

Coverage includes:
- help/version
- local session inspect (no network, no secret leakage)
- missing/malformed session handling
- session save explicit copy + 0600 permission + no-overwrite default
- auth status local default (no network) and explicit session metadata mode
- auth login mocked flow including 2FA + explicit save
- existing-session overwrite protection
- profile command dispatch through mocked SDK APIs
- session restore/logout mocked flows
- profile not-found exit code
- module entrypoint `python -m minesweeper_sdk.cli.main --help`

Commands run:
- `PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_v080_dx_and_cli.py tests/unit/test_sdk_codecs_and_schemas.py` => **22 passed**
- `PYTHONPATH=src python -m pytest -q` => **288 passed, 1 skipped**
- `PYTHONPATH=src python -m compileall -q src/minesweeper_sdk` => pass
- `python -m ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py` => pass (ruff available)
- `python -m build --version` / build available (`build 1.4.3`)
- `python -m build --sdist --wheel --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-cli-build2` => built `minesweeper_sdk-0.10.0.tar.gz` and `minesweeper_sdk-0.10.0-py3-none-any.whl`
- Built wheel smoke import (`PYTHONPATH` pointed at wheel): `from minesweeper_sdk.cli import main` OK; `main(['--version'])` printed `msw-sdk 0.10.0`.
- Packaging metadata check: wheel contains `msw_sdk-0.10.0.dist-info/entry_points.txt` with `msw-sdk = minesweeper_sdk.cli:main` and legacy `minesweeper-sdk = minesweeper_sdk.__main__:main`.

Not fully run / blockers:
- Full-repo `ruff` has pre-existing lint issues outside this milestone (CLI files pass).
- Full `mypy` not executed as a passing gate in this Termux environment (previous milestones reported environment limitations; not claimed here).
- Console-script executable installation from wheel not executed in-system; module/wheel smoke verified.

## Known limitations / next steps

- `auth login` non-interactive 2FA requires operator-supplied `--otp-code`; no auto-resend/auto-submit.
- Profile command coverage is intentionally minimal and read-only (`show/inventory/equipment/talents`).
- `auth logout` relies on session restore/connect then SDK logout; if remote logout fails, CLI reports error unless explicit local deletion was requested.
- No live account tests were performed.
- Possible next step: add CLI commands for safe public reads (`players search`, `leaderboards online`) once contract/output is finalized.

## Files changed for this milestone

- `pyproject.toml` (entry point)
- `src/minesweeper_sdk/cli/__init__.py`
- `src/minesweeper_sdk/cli/__main__.py`
- `src/minesweeper_sdk/cli/main.py`
- `tests/unit/test_cli_msw_sdk.py`
- `README.md`
- `docs/CLI.md`
- `docs/README.md`
- `docs/QUICKSTART.md`
- `docs/API_REFERENCE.md`
- `docs/dev/HANDOFF_OFFICIAL_CLI.md`

Preserved unrelated dirty file: `examples/auth/authenticated_quickstart.py`.
