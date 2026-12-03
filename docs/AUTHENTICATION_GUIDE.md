# Authentication Guide (`minesweeper-sdk`)

## Quick Start (Termux)

Run the interactive login example directly in Termux:

```bash
cd ~/minesweeper-online
python3 examples/auth/authenticated_quickstart.py
```

Or run the non-interactive guest verification CLI:

```bash
python3 examples/auth/auth_live_verification.py --guest-only
```

---

## 1. Prerequisites & Installation

- Python `3.14+` and `aiohttp >= 3.14`
- Editable install inside the repository:
  ```bash
  pip install --no-build-isolation --no-deps -e .
  ```

## 2. Interactive Login Walkthrough

When you run `python3 examples/auth/authenticated_quickstart.py`:
1. The script prompts for your Minesweeper Online `username` or `email` via standard input.
2. It prompts for your `password` via `getpass.getpass()` (characters are hidden on screen and never logged or saved).
3. `await client.auth.login(username, password)` opens a guest session if needed, sends `SignInWS`, closes the guest socket, applies the returned session credentials, and calls `GET /authorize` to populate your authenticated `SessionInfo`.
4. If your account has two-factor authentication (2FA) enabled, `login()` raises `TwoFactorRequiredError` carrying a `TwoFactorChallenge` (with `email` and `purpose`). The script prompts for the 6-digit verification code via `getpass.getpass()` and calls `await client.auth.complete_2fa(code)`.
5. After running a `PublicReadOnly` query (`get_players_online_count()`), it demonstrates `refresh()` and `logout()`.

## 3. Python SDK Usage

```python
import asyncio
import getpass
from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    TwoFactorRequiredError,
)

async def main() -> None:
    cfg = ClientConfig(auth=AuthConfig(device_id="demo001"))
    async with MinesweeperClient(cfg) as client:
        username = input("Username or email: ").strip()
        password = getpass.getpass("Password: ")
        try:
            info = await client.auth.login(username, password)
        except TwoFactorRequiredError as exc:
            print(f"2FA required ({exc.challenge.purpose}, target={exc.challenge.email})")
            code = getpass.getpass("6-digit 2FA code: ")
            info = await client.auth.complete_2fa(code)
            del code
        finally:
            del password

        print("is_authenticated:", client.auth.is_authenticated)
        print("session_info:", client.auth.get_session_info())
        print("online:", await client.leaderboards.get_players_online_count())

        await client.auth.refresh()
        await client.auth.logout()

asyncio.run(main())
```

## 4. Guest vs. Authenticated Sessions

- **`await client.auth.initialize()`**:
  - Without `AuthConfig.session_token`: calls `GET /authorize?s=&d=<device_id>&f=<fingerprint>` and creates a **guest** session (`SessionInfo(guest=True, authenticated=False, username=None)`).
  - With `AuthConfig(device_id="...", session_token="...")`: restores the session associated with that token.
- **`await client.auth.login(username_or_email, password)`**:
  - Sends `SignInWS` (`{"usernameOrEmail": ..., "password": ...}`) on role `"main"`.
  - On success, `client.auth.is_authenticated` becomes `True` and `SessionInfo.username` is populated.

## 5. Session Persistence & Metadata

- **Session metadata (`SessionInfo`)**: Includes non-secret fields `active`, `authenticated`, `guest`, `user_id`, `username`, `device_id`, `session_id` (server integer `sessionId`), `ticket_expires_at_ms`, `expired`, `revoked`, `is_premium`, `is_pro`, `main_node`, and `hint_node`. Secret `session_token` and `ticket` values are never included in `SessionInfo`, `repr()`, or logs.
- **In-memory default**: By default, sessions exist **only in memory** for the lifetime of the `MinesweeperClient` instance; `await client.close()` wipes all tokens and tickets.
- **Opt-in persistence**: Call `client.auth.save_session(path)` (or `save_session_file(...)`) after authentication completes to store only `device_id` and `session_token` with `0o600` file permissions. Server preference persistence is separate (`ServerSelectionConfig.persist_preference/preference_file`) and never stores auth secrets.
- **Opt-in restoration without login/OTP**:
  ```python
  client = await MinesweeperClient.from_session_file("~/.config/minesweeper-sdk/session.json")
  async with client:
      info = client.auth.get_session_info()
      print(info.username, info.session_id)
  ```
  If the saved token is expired or revoked, `from_session_file()` / `client.auth.restore_session()` raises `SessionExpiredError` instead of falling back to a guest session.
- In `examples/auth/authenticated_quickstart.py`, pass `--session-file PATH --save-session` to save after login, and `--restore-session PATH` on subsequent runs to restore without username/password/OTP.

### 5.1. Game Server Selection with Auth

Game server selection is a **game-role** concern (`selectable node = role=="game" && continent!=null`). It must not fabricate server-change RPCs and must not assume session portability across servers.

```python
from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig

cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual", preferred_server="lon2"))
async with MinesweeperClient(cfg) as client:
    # Set preference before auth/connect as needed (no fake RPC).
    await client.set_game_server("_best", apply=False)

    info = await client.auth.login(username, password)
    # Main/hint endpoints are resolved by verified role mapping from user_id;
    # game server is selected separately when connecting role "game".
    await client.connect_role("game")
```

- `from_session_file(..., game_server=..., apply_server=False, connect_role=...)` can set preference before restore and connect a role after restore.
- `connect(role=..., session_file=..., game_server=...)` can set preference before session restore/initialize and role connect.
- `set_game_server(..., apply=True)` performs controlled reinit only; on apply failure it emits `server_selection_apply_failed` with `session_portability="UNKNOWN"` and does not delete credentials/session.

## 6. Refresh & Logout

- **`await client.auth.refresh()`**: Re-calls `GET /authorize` with the active in-memory `session_token` to obtain a fresh `ticket` and `ticketExpiresAt`, preserving the same authenticated identity (`user_id`, `username`).
- **`await client.auth.logout()`**: Closes all active role WebSocket connections (`roles.close_all()`), clears the profile cache, and wipes `SessionState` (`active=False`, `authenticated=False`, `user_id=None`, `username=None`).

## 7. Two-Factor Authentication (2FA) Support

- If an account has 2FA enabled, `SignInWS` returns an `auth` challenge object (`purpose`, `token`, `email`, `stage`, `resendAt`, `expiresAt`) instead of `credentials`.
- `login()` stores the challenge in memory and raises `TwoFactorRequiredError` (subclass of `AuthorizationError`) with `.challenge: TwoFactorChallenge` (the raw challenge `token` is redacted from `repr()` and `str()`).
- Call `await client.auth.complete_2fa(code, *, timeout=None)` with the 6-digit numeric verification code. This sends `User2faWS` (`{"action": "verify", "token": ..., "code": ...}`) on role `"main"`, closes old WebSocket connections, applies the returned `credentials`, and re-authorizes via `GET /authorize`.
- Call `await client.auth.resend_2fa(*, timeout=None)` to request a new code via `User2faWS` (`{"action": "resend", "token": ...}`).
- `login()` also accepts an optional `timeout` for the `SignInWS` RPC. For 2FA/auth RPCs, `timeout=None` uses `ClientConfig.request_timeout` (default `10.0s`).
- `client.auth.get_pending_2fa_challenge()` returns the current in-memory `TwoFactorChallenge` (or `None`) with redacted metadata; `challenge.to_safe_dict()` exposes only safe fields (`purpose`, `email`, `stage`, timestamps, `consumed`, `is_expired`, `can_resend`).
- Expired or already-consumed challenges and non-6-digit codes are rejected locally before sending an RPC.
- **Ambiguous network errors**: If the WebSocket closes or times out *after* `User2faWS` is sent, `complete_2fa()` raises `ConnectionClosedError` or `RPCTimeoutError` and **never automatically resubmits** the OTP. The pending challenge remains in memory for same-process recovery unless the operation was cancelled.
- **Non-blocking prompts**: Always collect interactive credentials/OTP via `await asyncio.to_thread(getpass.getpass, ...)` so the `asyncio` event loop continues answering Engine.IO `PING` heartbeats while the user reads their email.
- **Debug diagnostics**: Run `python3 examples/auth/authenticated_quickstart.py --debug` (or set `MSW_DEBUG=1`) for sanitized `minesweeper_sdk.auth` logs (tokens, OTPs, and passwords are never logged).
- **Verification status**: The `User2faWS` schema is `STATIC_VERIFIED` from `assets/index-1064.js`, and the SDK lifecycle (`complete_2fa`, `resend_2fa`, reconnect, disconnect/timeout non-retry, expiry/cancellation) is `MOCK_VERIFIED` in `tests/unit/test_auth_2fa.py`. Live account 2FA completion requires an operator's live credentials and email OTP.

## 8. Ambiguous 2FA Timeout Recovery

A `RPCTimeoutError` from `complete_2fa()` means the client did not receive server confirmation before timeout. It is **not** proof that the server accepted or rejected the OTP.

**Safe behavior (SDK):**
- Does **not** auto-resubmit the same OTP.
- Keeps the pending 2FA challenge in memory for the same `MinesweeperClient` process (unless cancelled/explicitly cleared by successful completion or fresh login).
- Exposes redacted challenge metadata via `client.auth.get_pending_2fa_challenge()` / `challenge.to_safe_dict()`.

**Same-process recovery example:**

```python
from minesweeper_sdk import ConnectionClosedError, RPCTimeoutError, TwoFactorRequiredError

try:
    info = await client.auth.login(username, password)
except TwoFactorRequiredError:
    code = getpass.getpass("6-digit 2FA code: ")
    while True:
        try:
            info = await client.auth.complete_2fa(code, timeout=30.0)
            break
        except (RPCTimeoutError, ConnectionClosedError):
            pending = client.auth.get_pending_2fa_challenge()
            if pending is None or pending.is_expired or pending.consumed:
                raise RuntimeError("2FA challenge is not recoverable; start login again")
            # Outcome unconfirmed: do NOT resend same OTP automatically.
            # Operator may inspect state, wait, or start a fresh login.
            # If operator chooses to retry manually in same process:
            code = getpass.getpass("Re-enter 6-digit 2FA code (manual retry): ")
```

**When to start a new login flow:**
- The process/client closed and in-memory pending challenge was lost.
- `get_pending_2fa_challenge()` returns `None`, or challenge is expired/consumed.
- You received an explicit authorization rejection indicating the challenge/code is invalid or expired.
- You intentionally want a new OTP/challenge; request resend only through explicit user action and SDK `resend_2fa()`.

**Limitations:**
- There is no safe SDK API to confirm an ambiguous OTP verification result without risking another OTP submission. Do not infer success from timeout.
- After process exit, pending challenge state is unavailable; recovery requires manual operator decision and usually a new login/challenge.

## 9. Troubleshooting

- **`ConfigError: device_id must be exactly 7 characters`**: Ensure `AuthConfig(device_id=...)` is omitted (auto-generated) or exactly 7 characters.
- **`AuthorizationError: Account login rejected`**: Check username/password; do not retry in an automated loop.
- **`SessionExpiredError: Cannot refresh: no active session token`**: Call `initialize()` or `login()` before `refresh()`.
- **`RPCTimeoutError` during `complete_2fa()`**: Treat as unconfirmed. Do not auto-resubmit OTP. Inspect `client.auth.get_pending_2fa_challenge()` in the same process; if lost/expired, start login again.

## 10. Security Considerations

- Never hardcode passwords or pass them via environment variables / command-line flags on shared systems.
- `SessionInfo` and `SessionState.__repr__()` never expose `ticket`, `session_token`, or passwords.
- Live verification status: guest `initialize()`, `connect_role("main")`, `refresh()`, `logout()`, and re-initialization are `LIVE_VERIFIED`; `SignInWS` account login and 2FA rejection are `MOCK_VERIFIED` pending operator-owned live account execution.

### 6.1. Post-2FA HTTP Authorization Recovery (Unconfirmed)

When `complete_2fa()` receives valid 2FA credentials but HTTP `/authorize` times out/fails/is cancelled, SDK does **not** report authenticated success and does **not** auto-resubmit OTP. It keeps a redacted in-memory recovery state so caller can explicitly retry HTTP authorization:

```python
from minesweeper_sdk import TransportError

try:
    info = await client.auth.complete_2fa(code, timeout=30.0)
except TransportError:
    pending = client.auth.get_pending_post_2fa_authorization()
    if pending is not None:
        # Explicit retry: HTTP /authorize only, no User2faWS resend/submit
        info = await client.auth.retry_post_2fa_authorization()
    else:
        raise
```

Notes:
- `get_pending_post_2fa_authorization()` returns redacted metadata only (no session/ticket/token).
- `retry_post_2fa_authorization()` is explicit and never resubmits OTP.
- `abort_post_2fa_authorization()` discards in-memory recovery state.
- `client.close()`/`auth.close()` clear recovery state.
