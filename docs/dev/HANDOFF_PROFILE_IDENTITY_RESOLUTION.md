# Handoff - Profile Identity Resolution & Session-Aware CLI (M24)

## Scope
- Fix `msw-sdk profile ...` identity resolution so profile commands can use an existing authenticated session when user ID is not explicitly provided.
- Keep CLI thin over existing SDK APIs; no auto-login/restore/save side effects; no live account operations.

## Baseline
- Branch: `main`
- Starting HEAD before M24 work: `da9fae7 fix(cli): improve msw-sdk UX and redaction`
- Preexisting dirty files preserved (not staged): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M examples/auth/authenticated_quickstart.py`

## Reproduced issue
- `msw-sdk profile` (no args, no default session) returned usage error: `user_id is required (pass --user-id or use --session-file for an authenticated session)` (exit 2).
- Root cause: profile commands only accepted explicit `--user-id` or explicit `--session-file`; they did not use the SDK's existing default session path mechanism.

## Implementation
- `src/minesweeper_sdk/cli/main.py`
  - Added shared profile session-source resolver (`_resolve_profile_session_path`) with explicit priority:
    1. explicit `--user-id` (wins; no session identity lookup needed)
    2. explicit `--session-file` (must exist/parse; restored via existing SDK `from_session_file`)
    3. default session path `~/.config/minesweeper-sdk/session.json` only when it exists (safe default)
    4. no identity source => structured usage error with guidance
  - Added shared identity payload/error helpers for consistent profile command behavior and JSON fields (`user_id_source`, `session_file`, `session_source`).
  - Updated `profile show` and `profile inventory` to resolve missing user ID from restored authenticated session context (`client.auth.get_session_info().user_id`) after explicit session restore; no extra profile-lookup network call added for identity resolution.
  - Kept `profile equipment`/`profile talents` session-aware using the same session-source resolver (default session if present; explicit session if provided).
  - Explicit `--user-id` now bypasses default-session restore (prevents unnecessary auth/network failure from an unrelated broken default session file).
  - No auto-login, no session save/overwrite, no session deletion. Existing redaction/error mapping preserved.

## Identity/session semantics
- Session file existence != valid session. CLI only treats session as identity source after SDK restore/parse succeeds.
- Malformed/missing/expired/revoked session files surface as existing CLI auth/session errors (mapped by SDK exceptions), not guessed IDs.
- If restored session has no `user_id`, CLI returns clear `missing_user_id` usage error (no fallback guess).

## Tests (mocked/no live network/accounts)
Updated `tests/unit/test_cli_msw_sdk.py`:
- no default session + no user_id => fast fail, no network/client construction
- default session exists => profile resolves `user_id` from restored session context
- explicit `--user-id` overrides session identity (session not consulted)
- custom `--session-file` resolves identity
- malformed session file / expired restore => auth errors, no secret leakage
- session restored but missing `user_id` => clear usage error
- `profile show/inventory/equipment/talents` share session-aware resolution
- existing human/JSON redaction regressions remain covered

## Validation
Commands run (local only):

```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py
# 25 passed

PYTHONPATH=src python -m pytest -q
# 302 passed, 1 skipped

PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py
# pass

ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py
# All checks passed!

python -m build --wheel --sdist --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-cli-build-m24
# Successfully built minesweeper_sdk-0.10.0-py3-none-any.whl and minesweeper_sdk-0.10.0.tar.gz
```

Packaging smoke (clean temp venv, wheel install `--no-deps`, `--system-site-packages`):

```bash
python -m venv --system-site-packages /data/data/com.termux/files/home/.cache/opencode/tmp/mswcli-venv-m24
.../mswcli-venv-m24/bin/python -m pip install --no-deps --force-reinstall .../minesweeper_sdk-0.10.0-py3-none-any.whl
.../mswcli-venv-m24/bin/msw-sdk --version   # msw-sdk 0.10.0
.../mswcli-venv-m24/bin/msw-sdk --help      # exit 0
.../mswcli-venv-m24/bin/msw-sdk             # prints help, exit 0
.../mswcli-venv-m24/bin/python -m minesweeper_sdk --help  # legacy help OK
```

## Security/compatibility
- No real credentials/sessions/tokens/OTP secrets used or emitted.
- No live login/logout/session restore against real services.
- Backward-compatible CLI/public API preserved; behavior change is narrow: missing `--user-id` can now resolve via explicit/default session when available.
- Legacy `python -m minesweeper_sdk` / `minesweeper-sdk` entry point still works.

## Remaining limits / unresolved
- Profile identity resolution requires a session that restores to an authenticated context containing `user_id`; session files do not store `user_id` locally (by current persistence format) so restore is required.
- Default-session fallback is used only when the default session file exists and no explicit identity override makes it unnecessary (`--user-id` bypasses default-session restore for show/inventory). A malformed/expired default session will surface as an auth/session error (explicit, safer than silent guessing).
- `profile inventory` without `--user-id` now resolves identity via session (explicit/default) instead of guessing anonymous `userId=0`.
- No live-account smoke performed.

## Commit
- `e50dd8f` `fix(cli): resolve profile identity from session`
- Files: `src/minesweeper_sdk/cli/main.py`, `tests/unit/test_cli_msw_sdk.py`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`
- Intentionally not staged/preserved dirty: `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `examples/auth/authenticated_quickstart.py`

## Next steps
- Consider documenting default-session identity fallback for `msw-sdk profile` in `docs/CLI.md`.
- Consider a small UX note when default session is invalid, suggesting `--user-id` or `--session-file`.
