# Forensic Audit: User2faWS ConnectionClosedError and HTTP authorize Timeout

**Date:** 2026-12-03  
**Scope:** Read-only audit of `msw-online-sdk` source, tests, git history, and user-provided logs.  
**Guardrails:** No live login/OTP/resend/submit. No session file or credential/token/OTP access. No code/config/dependency changes.

## 1) Reported log evidence

- `User2faWS`, `req_id=1001`: `ConnectionClosedError`, `request_sent=True`, `transport_connected=False`, `authorized=False`.
- After user selects `n` to enter a new OTP, `complete_2fa()` reaches `_apply_credentials_and_authorize(creds)`.
- HTTP `authorize()` at `transport/http.py:98` ends with `asyncio.TimeoutError`, with `CancelledError` beneath.

## 2) Timeline (log + code correlation)

| Order | Event | Evidence / Correlation |
|---|---|---|
| T1 | `User2faWS` `req_id=1001` sent, then `ConnectionClosedError` with disconnected/unauthorized transport | `auth/authorization.py:264-276` sends verify via `_user_2fa_sender`; `client.py:569-573`, `337-557` allocates/registers RPC, sends request, sets `request_sent=True`, waits `asyncio.wait_for(fut)`. Disconnect/fail propagates `ConnectionClosedError` through `roles/connection.py:126-160`, `rpc/correlation.py:102-111`, `transport/websocket.py` read/close/error paths. |
| T2 | User selects `n`; `complete_2fa()` called again | `examples/auth/authenticated_quickstart.py:189-214`: on `RPCTimeoutError/ConnectionClosedError` during 2FA verify, prompt offers `[r]etry same code, [n]ew code, [q]uit`; both `r` and `n` continue loop and call `complete_2fa()` again. `n` changes only operator input, no resend/submit branch. |
| T3 | `complete_2fa()` reaches `_apply_credentials_and_authorize(creds)` | Occurs only when `User2faWS` response is dict, has no `auth`, no `error`, and has `credentials.session` + `credentials.ticket` (`auth/authorization.py:289-310`). Before apply, challenge is marked consumed and pending challenge cleared (`308-310`). |
| T4 | HTTP authorize at `transport/http.py:98` raises `asyncio.TimeoutError` with `CancelledError` beneath | `transport/http.py:89-111` performs `session.get(..., timeout=self._timeout)` at line 98 and catches only `aiohttp.ClientError` as `TransportError`. `asyncio.TimeoutError` is not caught/wrapped; `CancelledError` beneath is consistent with aiohttp timeout/cancellation internals (hypothesis). |

## 3) Call graph / file:line map

```text
examples/auth/authenticated_quickstart.py:173-226
  -> auth.login(...) / complete_2fa(code, timeout=...) loop
  -> catches RPCTimeoutError/ConnectionClosedError/AuthorizedWaitTimeoutError
  -> on 2FA verify timeout/close: no OTP auto-resubmit; prompts r/n/q

src/minesweeper_sdk/auth/authorization.py:235-310  complete_2fa()
  -> validate 6-digit code
  -> async with _auth_lock
  -> resolve pending challenge; reject missing/consumed/expired
  -> if !state.is_active: authorize(guest session), preserve challenge
  -> _user_2fa_sender({"action":"verify","token":<redacted>,"code":<redacted>}, timeout)
       src/minesweeper_sdk/client.py:569-573 _send_user_2fa_rpc
       src/minesweeper_sdk/client.py:337-557 _send_main_auth_rpc("User2faWS")
         -> ensure/connect main role, refresh_client_version()
         -> tracker.allocate_and_register() => req_id/fut
         -> transport.send_event("request", [ctrl,payload,req_id,client_version])
         -> wait_for(fut, eff_timeout)
         -> TimeoutError: tracker.cancel + raise RPCTimeoutError
         -> BaseException: tracker.cancel + log + re-raise

src/minesweeper_sdk/roles/connection.py:126-160,347-448
  -> on transport disconnect/error: fail_node pending RPCs, clear authorized state
  -> response event: resolve ApiEvent/SkipEvent; reject known/unhandled error handlers

src/minesweeper_sdk/transport/websocket.py
  -> read loop / heartbeat / close / decode / dispatch
  -> disconnect notify + fail/reconnect policy; reconnect does not replay RPC

src/minesweeper_sdk/rpc/correlation.py:47-111
  -> pending keyed by (node, req_id)
  -> fail_node sets ConnectionClosedError on pending futures

On valid User2faWS credentials response:
src/minesweeper_sdk/auth/authorization.py:308-310
  -> challenge.consumed=True; _pending_2fa=None
  -> _apply_credentials_and_authorize(creds)

src/minesweeper_sdk/auth/authorization.py:359-370  _apply_credentials_and_authorize()
  -> await _disconnect_all()                # client.py:328-330 roles.close_all(), clear profile cache
  -> state.apply_credentials(creds)         # session.py:88-99
  -> await authorize(http_session, session_token=state._session_token)
  -> return get_session_info()
  except BaseException: state.clear(); raise

src/minesweeper_sdk/auth/authorization.py:132-176  authorize()
  -> HttpBootstrapClient.authorize(...)

src/minesweeper_sdk/transport/http.py:89-111  HttpBootstrapClient.authorize()
  -> GET /authorize?s=<session>&d=<device>&f=<fingerprint>
  -> timeout=ClientTimeout(total=connect_timeout), default 15s (config.py:83,87)
  -> catches aiohttp.ClientError only -> TransportError
  -> asyncio.TimeoutError propagates uncaught
```

## 4) Investigation findings

### A. User2faWS

**Proven (code + provided log):**
- Request was sent before failure: `_send_main_auth_rpc` sends request, sets `request_sent=True`, logs `auth_rpc_request_sent`, then awaits future (`client.py:384-409`).
- `req_id=1001` is consistent with allocator/register flow (`correlation.py:47-58`, allocator starts 1000).
- `ConnectionClosedError` can be surfaced by pending future failure on disconnect. `RoleConnection`/transport disconnect paths fail node pending RPCs (`roles/connection.py:126-160`; `transport/websocket.py` disconnect/error handling; `rpc/correlation.py:102-111`).
- `_send_main_auth_rpc` does not specially handle `ConnectionClosedError`; it cancels tracker entry (no-op if already popped), logs `auth_rpc_error`, re-raises (`client.py:531-557`).
- `complete_2fa()` does **not** auto-resubmit OTP on `ConnectionClosedError/RPCTimeoutError/TransportError`; it logs and re-raises, preserving pending challenge (`auth/authorization.py:284-287`). Existing tests cover this (`tests/unit/test_auth_2fa.py`).

**Hypothesis / not proven:**
- Root transport cause (server close, network drop, heartbeat timeout, Engine.IO close, WS error, cancellation/contention) is **unknown**; log only proves disconnected/unauthorized state at error time.
- Whether server received/processed OTP is **unknown**. No server response evidence for `req_id=1001`.
- Reconnect may be attempted by transport if enabled, but old RPC is not replayed; this is code behavior, not runtime proof for this incident.

**No conclusion:** Do not conclude OTP was correct or incorrect.

### B. Credentials and HTTP authorize

**Proven:**
- `_apply_credentials_and_authorize(creds)` is called only after `User2faWS` verify returns valid credentials object with `session` and `ticket` and no `auth/error` (`auth/authorization.py:289-310`).
- Credentials come from `payload["credentials"]` in that response; `SessionState.apply_credentials` copies session/ticket/sessionId/ticketExpiresAt and sets `revoked=False` (`session.py:88-99`). Values must not be logged.
- `complete_2fa()` clears pending challenge before calling apply (`auth/authorization.py:308-310`).
- Apply flow: `disconnect_all()` -> `apply_credentials()` -> `authorize()` -> `get_session_info()`; on `BaseException`, `state.clear()` then re-raise (`auth/authorization.py:359-370`).
- HTTP authorize uses `GET {base_url}/authorize?s=...&d=...&f=...`, `aiohttp.ClientTimeout(total=self._timeout)`, default 15s from `ClientConfig.connect_timeout`. Catches only `aiohttp.ClientError` -> `TransportError` (`transport/http.py:89-111`, `config.py:83,87`).
- `asyncio.TimeoutError` is not an `aiohttp.ClientError`; it can propagate uncaught from `http.py:98`, matching reported log.
- If post-2FA authorize times out, client-side recovery state is lost: challenge already cleared, credentials already applied, then `state.clear()` wipes session state. Client becomes unauthenticated with no in-process 2FA challenge.

**Hypothesis / not proven:**
- Timeout cause (DNS/TLS/connect/read/server stall/cancellation/resource contention) cannot be distinguished from available evidence.
- Whether returned credentials were server-valid/committed is unknown.
- Shared aiohttp session health may influence behavior, but `_disconnect_all()` does not close HTTP session and `_ensure_http_session()` recreates only when missing/closed (`client.py:323-330`).

### C. Regression and design

**Existing tests reviewed:**
- `tests/unit/test_auth_2fa.py`: 2FA flow, invalid/expired/consumed challenge, reconnect before verify, no auto-retry on disconnect/timeout, timeout preserves challenge and same-client recovery, resend/legacy sender, secret redaction checks.
- `tests/unit/test_auth_diagnostics.py`: auth RPC timeout/cancel/disconnect diagnostics; authorized wait timeout classification.
- `tests/unit/test_authorized_wait_quickstart.py`: quickstart classification for authorized wait timeout.
- `examples/auth/authenticated_quickstart.py`: handles `RPCTimeoutError/ConnectionClosedError/AuthorizedWaitTimeoutError` and auth/SDK errors; 2FA verify ambiguous timeout/close path preserves challenge prompt. It does **not** explicitly catch raw `asyncio.TimeoutError` from unwrapped HTTP authorize path.

**Gaps / needed regression tests:**
1. `User2faWS` connection closes before response: pending RPC cleaned, exactly one terminal exception, no OTP auto-resubmit, challenge preserved as ambiguous/recoverable.
2. Valid `User2faWS` credentials response but HTTP authorize times out (`asyncio.TimeoutError`/`aiohttp.ServerTimeoutError` as applicable): no fake success; state is explicit and safe; define/verify recoverability semantics (no silent loss).
3. HTTP authorize success after 2FA: authenticated SessionInfo, challenge cleared, disconnect-all called, no secret leakage.
4. Cleanup/reconnect does not lose/duplicate pending RPCs: single terminal outcome, tracker empty, reconnect does not replay RPC.
5. Authentication state after authorize timeout is explicit and unconfirmed; quickstart surfaces consistent recovery message without blind OTP retry.

## 5) Root cause assessment

| Finding | Classification | Confidence | Evidence |
|---|---|---:|---|
| `User2faWS` req_id=1001 failed with `ConnectionClosedError` after request send and before correlated response; pending RPC cleanup/failure path is plausible and consistent | Proven by code+log | High | `client.py:381-557`, `roles/connection.py:126-160`, `rpc/correlation.py:102-111`, user log |
| `complete_2fa()` does not auto-resubmit OTP on ambiguous transport timeout/close | Proven | High | `auth/authorization.py:284-287`, `tests/unit/test_auth_2fa.py` |
| HTTP authorize timeout at `transport/http.py:98` can propagate raw `asyncio.TimeoutError` | Proven by code+log | High | `transport/http.py:98,110-111`, user log |
| Post-2FA authorize exception can clear all session state after challenge was already cleared, creating in-process recovery loss | Proven by code | High | `auth/authorization.py:308-310,359-370` |
| Actual cause of WS close / authorize timeout (network/server/cancel/contention) | Hypothesis | Low | No network/server telemetry |
| 2FA success/failure on server | Unknown | N/A | No server-side confirmation |

## 6) Unverifiable without server-side/runtime evidence

- Whether server received and accepted/rejected OTP for `req_id=1001`.
- Whether server emitted any response for `req_id=1001` before connection closed.
- Exact WS close cause (remote close code, heartbeat, network path, server policy).
- HTTP authorize timeout stage (DNS/TLS/connect/write/read/server processing) and server-side outcome.
- Whether credentials returned by `User2faWS` remained usable after authorize timeout.

## 7) Minimal fix proposal (NOT implemented)

1. **Wrap HTTP authorize timeout/cancellation consistently** in `transport/http.py`: catch `asyncio.TimeoutError` (and define policy for `CancelledError`) and map to SDK transport timeout/error with redacted context. Keep `aiohttp.ClientError` mapping.
2. **Make post-2FA credential application atomic/recoverable**: avoid `state.clear()` wiping recoverable state after credentials were received but authorize/bootstrap failed. Represent outcome as explicit unconfirmed/recoverable state; never auto-retry OTP or auto-resubmit `User2faWS`.
3. **Quickstart consistency**: handle post-2FA authorize timeout with same unconfirmed/recovery messaging; no fake success.
4. **Add regression tests** listed in section 4C.
5. **Add redacted diagnostics** for post-2FA authorize start/failure/success (no query/token/session/OTP values).

## 8) Audit notes

- No files were modified except this report.
- No tests were executed as part of this audit.
- No live authentication was attempted.
