# Handoff - CLI UX Validation (M23)

## Scope
- Validate and fix reproducible `msw-sdk` CLI UX/integration issues on top of committed M22 official CLI (`7ce69f8`).
- No live account operations, no session restore/login/logout against real services, no credential/token/OTP persistence in logs or test artifacts.
- No SDK profile schema changes for presentation; no unrelated refactors.

## Baseline
- Branch: `main`
- Starting HEAD: `7ce69f8 feat(cli): add official minesweeper sdk CLI`
- Preexisting dirty worktree file preserved (not staged/modified by M23): `M examples/auth/authenticated_quickstart.py`

## Reproduced Issues (before fix)
- `PYTHONPATH=src python -m minesweeper_sdk.cli.main` (no args) printed argparse usage error and exited `2` (`the following arguments are required: command`).
- `PYTHONPATH=src python -m minesweeper_sdk.cli.main --version` worked (exit `0`, `msw-sdk 0.10.0`).
- Legacy `PYTHONPATH=src python -m minesweeper_sdk --help` worked (exit `0`); legacy no-arg/`--version` showed missing-command argparse error exit `2` (existing behavior, not changed).
- `msw-sdk profile --user-id 123` human output was hard to scan (single-line nested dict repr) though it preserved fields.

## Fixes Implemented
- `src/minesweeper_sdk/cli/main.py`
  - No-arg UX: `msw-sdk` with no command now prints help and exits `0`.
  - `--json` with no command returns structured error payload (`ok=false`, `code=missing_command`) and exits `2` (machine-actionable usage error).
  - Human output formatter: renders nested dict/list/scalar values as indented key/value lines for readability; preserves `null` and unknown/extra fields.
  - Redaction: JSON and human formatting both pass through `_json_ready()` sensitive-key redaction (`token/password/secret/otp/cookie/authorization/credential/ticket`) including nested `raw_payload`.
  - No unintended network: `profile show` now fails fast when `--user-id` is missing and no session file can provide identity (before client construction).
  - Small cleanup: typing/import cleanup, narrower `to_dict()` conversion exception handling.
- `src/minesweeper_sdk/cli/__init__.py`
  - Kept lazy `main()` export to avoid package/module shadowing issues during monkeypatch/import (`python -m minesweeper_sdk.cli.main`).
- `tests/unit/test_cli_msw_sdk.py`
  - Added/updated regression tests for no-arg help UX, no-arg JSON usage error, readable human profile output, nested `raw_payload` redaction in human+JSON modes, null/unknown field preservation, missing-`user_id` no-network fast-fail, and legacy entry point subprocess behavior (`python -m minesweeper_sdk --help`, `info --json`).

## Validation
Commands run (all local, no live account operations):

```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py
# 19 passed

PYTHONPATH=src python -m pytest -q
# 296 passed, 1 skipped

PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py
# pass

ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py
# All checks passed!

python -m build --wheel --sdist --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-cli-build-m23
# Successfully built minesweeper_sdk-0.10.0-py3-none-any.whl and minesweeper_sdk-0.10.0.tar.gz
```

Packaging smoke (clean temp venv, wheel install with `--no-deps`, `--system-site-packages` for environment deps; no main env mutation):

```bash
python -m venv --system-site-packages /data/data/com.termux/files/home/.cache/opencode/tmp/mswcli-venv-m23
.../mswcli-venv-m23/bin/python -m pip install --no-deps --force-reinstall .../minesweeper_sdk-0.10.0-py3-none-any.whl
.../mswcli-venv-m23/bin/python -m minesweeper_sdk.cli --version   # msw-sdk 0.10.0
.../mswcli-venv-m23/bin/msw-sdk --help                            # prints help, exit 0
.../mswcli-venv-m23/bin/msw-sdk                                   # prints help, exit 0
.../mswcli-venv-m23/bin/python -m minesweeper_sdk --help          # legacy help OK
.../mswcli-venv-m23/bin/python -m minesweeper_sdk info --json     # legacy info JSON OK
```

## Security/Compatibility Notes
- No real credentials/sessions/tokens/OTP secrets were used or emitted.
- Session file tests used synthetic local fixtures; secret-like values were asserted absent from captured output.
- Legacy console/module entry remains available: `python -m minesweeper_sdk` and `minesweeper-sdk`.
- New official command remains: `msw-sdk`.

## Limits / Not Run
- No live Minesweeper Online login/logout/session restore/profile network calls.
- No destructive/session-mutating live operations.
- `python -m ruff` is unavailable in this environment (`No module named ruff`), but `ruff` binary (`0.17.6`) was available and used.
- Full-suite pytest was run after M23 code/test/lint fixes (`296 passed, 1 skipped`).

## Commit
- `5b7a1a4` `fix(cli): improve msw-sdk UX and redaction`
- Committed files: `src/minesweeper_sdk/cli/__init__.py`, `src/minesweeper_sdk/cli/main.py`, `tests/unit/test_cli_msw_sdk.py`, `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`
- Intentionally not staged/committed: preexisting dirty `examples/auth/authenticated_quickstart.py`

## Next Steps
- Consider documenting the intentional no-arg help behavior in `docs/CLI.md` (currently implied by tests/smoke).
- If desired, add a small CLI contract test for `python -m minesweeper_sdk --version`/no-arg behavior to lock legacy expectations explicitly.
- Continue next milestone only after user confirmation; do not push.
