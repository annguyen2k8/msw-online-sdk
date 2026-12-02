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
- **Opt-in persistence**: Call `client.auth.save_session(path)` (or `save_session_file(...)`) after authentication completes to store only `device_id` and `session_token` with `0o600` file permissions.
- **Opt-in restoration without login/OTP**:
  ```python
  client = await MinesweeperClient.from_session_file("~/.config/minesweeper-sdk/session.json")
  async with client:
      info = client.auth.get_session_info()
      print(info.username, info.session_id)
  ```
  If the saved token is expired or revoked, `from_session_file()` / `client.auth.restore_session()` raises `SessionExpiredError` instead of falling back to a guest session.
- In `examples/auth/authenticated_quickstart.py`, pass `--session-file PATH --save-session` to save after login, and `--restore-session PATH` on subsequent runs to restore without username/password/OTP.

## 6. Refresh & Logout

- **`await client.auth.refresh()`**: Re-calls `GET /authorize` with the active in-memory `session_token` to obtain a fresh `ticket` and `ticketExpiresAt`, preserving the same authenticated identity (`user_id`, `username`).
- **`await client.auth.logout()`**: Closes all active role WebSocket connections (`roles.close_all()`), clears the profile cache, and wipes `SessionState` (`active=False`, `authenticated=False`, `user_id=None`, `username=None`).

## 7. Two-Factor Authentication (2FA) Support

- If an account has 2FA enabled, `SignInWS` returns an `auth` challenge object (`purpose`, `token`, `email`, `stage`, `resendAt`, `expiresAt`) instead of `credentials`.
- `login()` stores the challenge in memory and raises `TwoFactorRequiredError` (subclass of `AuthorizationError`) with `.challenge: TwoFactorChallenge` (the raw challenge `token` is redacted from `repr()` and `str()`).
- Call `await client.auth.complete_2fa(code)` with the 6-digit numeric verification code. This sends `User2faWS` (`{"action": "verify", "token": ..., "code": ...}`) on role `"main"`, closes old WebSocket connections, applies the returned `credentials`, and re-authorizes via `GET /authorize`.
- Call `await client.auth.resend_2fa()` to request a new code via `User2faWS` (`{"action": "resend", "token": ...}`).
- Expired or already-consumed challenges and non-6-digit codes are rejected locally before sending an RPC.
- **Ambiguous network errors**: If the WebSocket closes or times out *after* `User2faWS` is sent, `complete_2fa()` raises `ConnectionClosedError` or `RPCTimeoutError` and **never automatically resubmits** the OTP.
- **Non-blocking prompts**: Always collect interactive credentials/OTP via `await asyncio.to_thread(getpass.getpass, ...)` so the `asyncio` event loop continues answering Engine.IO `PING` heartbeats while the user reads their email.
- **Debug diagnostics**: Run `python3 examples/auth/authenticated_quickstart.py --debug` (or set `MSW_DEBUG=1`) for sanitized `minesweeper_sdk.auth` logs (tokens, OTPs, and passwords are never logged).
- **Verification status**: The `User2faWS` schema is `STATIC_VERIFIED` from `assets/index-1064.js`, and the SDK lifecycle (`complete_2fa`, `resend_2fa`, reconnect, disconnect/timeout non-retry, expiry/cancellation) is `MOCK_VERIFIED` in `tests/unit/test_auth_2fa.py`. Live account 2FA completion requires an operator's live credentials and email OTP.

## 8. Troubleshooting

- **`ConfigError: device_id must be exactly 7 characters`**: Ensure `AuthConfig(device_id=...)` is omitted (auto-generated) or exactly 7 characters.
- **`AuthorizationError: Account login rejected`**: Check username/password; do not retry in an automated loop.
- **`SessionExpiredError: Cannot refresh: no active session token`**: Call `initialize()` or `login()` before `refresh()`.

## 9. Security Considerations

- Never hardcode passwords or pass them via environment variables / command-line flags on shared systems.
- `SessionInfo` and `SessionState.__repr__()` never expose `ticket`, `session_token`, or passwords.
- Live verification status: guest `initialize()`, `connect_role("main")`, `refresh()`, `logout()`, and re-initialization are `LIVE_VERIFIED`; `SignInWS` account login and 2FA rejection are `MOCK_VERIFIED` pending operator-owned live account execution.
