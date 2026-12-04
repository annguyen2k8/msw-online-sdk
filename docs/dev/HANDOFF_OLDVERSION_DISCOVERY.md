# Handoff: OldVersionEvent Build Discovery UA Fallback

## Scope

- Repository: `~/msw-online-sdk`
- Branch: `main`
- Base commit (before fix): `befc2ce62a2c4b789eb822faf1ecac3b794ce8d2`
- Fix commit: `1ffc00cb3b8297038f93da5280e4e551c27fa29a` (`fix(transport): retry build discovery with neutral user agent`)
- Task: validate and finalize UA-sensitive OldVersionEvent build discovery fix; preserve unrelated dirty worktree changes.

## Confirmed Root Cause

`OldVersionEvent` recovery reached homepage build discovery, but discovery returned `None` because the live homepage response is UA-dependent:

| User-Agent (sanitized pattern) | HTTP | Parseable build evidence | `parse_client_build_version` |
|---|---:|---|---:|
| SDK default: `minesweeper-sdk/<ver> (Python 3.14; aiohttp)` | 200 | only `styles-1071.css` (single asset, no `index-*.js`) | `None` (insufficient/ambiguous by design) |
| Neutral/browser-like UA | 200 | `styles/vendor/en/index-1071.*` | `1071` |

Evidence was collected by bounded read-only `GET https://minesweeper.online/` requests only (no auth, no RPC). The conservative parser behavior is correct; the failure was evidence acquisition under SDK default UA.

## Exact Discovery Stage Failure

1. `roles/connection.py` receives `response` with `OldVersionEvent`, rejects pending RPC as `RPCResponseError`, dispatches event, invokes old-version callback.
2. `client._on_protocol_old_version_event` marks client version stale.
3. `client.call_rpc` / `_send_main_auth_rpc` catch `OldVersionEvent`, await `_handle_old_version_recovery()`.
4. `_handle_old_version_recovery()` / `refresh_client_version(force=True)` single-flight refresh calls `_perform_client_version_refresh()`.
5. `_perform_client_version_refresh()` calls `HttpBootstrapClient.fetch_client_build_version()`.
6. `fetch_client_build_version()` got HTTP 200 but parser returned `None` for SDK-UA shell page; before fix it returned `None`.
7. Client kept active version, `discovered_client_version=None`, and caller received `RPCResponseError` with “Client build refresh did not detect a newer version”.

## Implementation

### Code change

`src/minesweeper_sdk/transport/http.py` - `HttpBootstrapClient.fetch_client_build_version`:

- Keeps existing target/timeout behavior (`base_url/`, timeout capped by client timeout / 5s).
- Attempts primary fetch with configured `User-Agent`.
- Returns parsed build immediately when found.
- Returns `None` without fallback when primary fetch fails due HTTP non-200/fetch exception (`ok == False`).
- Retries **once** with neutral fallback UA `Mozilla/5.0 (compatible; minesweeper-sdk/build-discovery)` only when primary response is HTTP 200 but parsed build evidence is `None`/ambiguous.
- No guessed build number, no parser weakening, no auth/session changes, no automatic RPC retry.

### Tests added

`tests/unit/test_old_version_fix.py`:

- `test_fetch_client_build_version_retries_with_fallback_ua_on_ambiguous_200`
  - Primary SDK-like UA gets HTTP 200 shell page with single `styles-1071.css` only.
  - Fallback UA gets full versioned assets including `index-1071.js`.
  - Asserts build `1071`, exactly 2 requests, second UA differs.
- `test_fetch_client_build_version_does_not_retry_fallback_when_primary_fails_http`
  - Primary returns HTTP 503; asserts `None` and exactly 1 request.
- `test_concurrent_old_version_events_share_single_discovery`
  - Two concurrent RPCs receive `OldVersionEvent` on stale build; homepage delayed 50ms.
  - Asserts one homepage discovery request, both callers get `RPCResponseError(handler_name=OldVersionEvent)` with explicit retry message, no automatic RPC retry (`seen_versions` remain `[1069]`), active/discovered become `1077`, configured remains `1069`, pending RPC count 0.
- `test_concurrent_old_version_events_failed_discovery_preserves_state`
  - Concurrent OldVersionEvent with homepage 503.
  - Asserts one discovery request, both callers get original OldVersionEvent error with “did not detect a newer version”, no automatic retry, active stays `1069`, discovered remains `None`, configured remains `1069`, pending RPC count 0.

## Validation

Executed in `/data/data/com.termux/files/home/msw-online-sdk`:

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest tests/unit/test_old_version_fix.py -q` | **24 passed** |
| `PYTHONPATH=src python -m pytest tests/unit/test_h2_h3_hardening.py -q` | **20 passed** |
| `PYTHONPATH=src python -m pytest tests/unit -q` | **160 passed** |
| `PYTHONPATH=src python -m pytest -q` | **196 passed, 1 skipped** |
| `PYTHONPATH=src python -m pytest -q -rs` | Skip: `tests/integration/test_auth_live_optin.py:17` - `MSW_TEST_USERNAME and MSW_TEST_PASSWORD not set` |
| `PYTHONPATH=src python -m compileall src/minesweeper_sdk/transport/http.py tests/unit/test_old_version_fix.py` | **Passed** |
| `PYTHONPATH=src python -m ruff --version` | **Unavailable** (`No module named ruff`) |
| `PYTHONPATH=src python -m mypy src/minesweeper_sdk/transport/http.py` / `python -m mypy` | **Blocked by environment**: mypy 2.4.1 internal ImportError loading `ast_serialize.abi3.so` (`PyExc_TypeError` dlopen failure) on Termux; not caused by patch |

No live authenticated recovery was validated. No credentials/sessions were inspected or used.

## Git / Files

### Intended fix files

- `src/minesweeper_sdk/transport/http.py`
- `tests/unit/test_old_version_fix.py`
- `docs/dev/HANDOFF_OLDVERSION_DISCOVERY.md`

### Preserved unrelated dirty file

- `examples/auth/authenticated_quickstart.py` - pre-existing unrelated modification; **do not stage/commit/revert**.

### Relevant functions

- `minesweeper_sdk.transport.http.parse_client_build_version`
- `minesweeper_sdk.transport.http.HttpBootstrapClient.fetch_client_build_version`
- `minesweeper_sdk.client.MinesweeperClient.refresh_client_version`
- `minesweeper_sdk.client.MinesweeperClient._perform_client_version_refresh`
- `minesweeper_sdk.client.MinesweeperClient._handle_old_version_recovery`
- `minesweeper_sdk.client.MinesweeperClient.call_rpc`
- `minesweeper_sdk.client.MinesweeperClient._send_main_auth_rpc`
- `minesweeper_sdk.roles.connection.RoleConnection._handle_packet`

## Remaining Uncertainties

- Live authenticated `OldVersionEvent` end-to-end recovery was **not** exercised against production credentials.
- Upstream may change UA filtering/build asset patterns again; fallback UA is defensive and read-only.
- The fallback uses a fixed neutral UA string; if upstream blocks it, discovery will still fail safely with original `RPCResponseError`.
- Mypy is currently unusable in this Termux environment due native extension incompatibility; type-check signal is incomplete.

## Next Concrete Steps

1. In a clean environment with working mypy/ruff, run project lint/type checks.
2. If live credentials are available in a controlled session, reproduce OldVersionEvent and confirm recovery updates `active/discovered` to current build and caller can explicitly retry.
3. Keep `examples/auth/authenticated_quickstart.py` out of commits unless intentionally addressed.
4. If upstream changes homepage shell behavior further, inspect sanitized homepage HTML variants before adjusting parser strictness; do not guess build numbers.
