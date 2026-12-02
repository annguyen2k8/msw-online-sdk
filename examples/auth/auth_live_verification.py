"""Interactive CLI for operator-owned live authentication verification (no secret logging).

Usage on Termux:
  python3 examples/auth/auth_live_verification.py --guest-only
  python3 examples/auth/auth_live_verification.py
"""

import argparse
import asyncio
import getpass

from minesweeper_sdk import AuthConfig, AuthorizationError, ClientConfig, MinesweeperClient


async def run_verification(*, guest_only: bool) -> dict[str, str]:
    results: dict[str, str] = {
        "1_guest_init": "NOT_TESTED",
        "2_account_login": "NOT_TESTED",
        "3_invalid_credentials": "NOT_TESTED",
        "4_two_factor_challenge": "NOT_TESTED",
        "5_session_restoration": "NOT_TESTED",
        "6_ticket_refresh": "NOT_TESTED",
        "7_logout_and_socket_close": "NOT_TESTED",
        "8_reinitialize_guest": "NOT_TESTED",
        "9_cache_invalidation": "NOT_TESTED",
    }

    cfg = ClientConfig(auth=AuthConfig(device_id="live043"))
    async with MinesweeperClient(cfg) as client:
        print("Step 1/6: Initializing guest session via GET /authorize...")
        guest = await client.auth.initialize()
        if guest.active and guest.guest:
            results["1_guest_init"] = "LIVE_VERIFIED"
            print(f"[LIVE_VERIFIED] Guest session active | user_id={guest.user_id} | guest={guest.guest} | authenticated={guest.authenticated}")

        print("\nStep 2/6: Refreshing guest ticket...")
        ref = await client.auth.refresh()
        if ref.active:
            results["6_ticket_refresh"] = "LIVE_VERIFIED"
            print(f"[LIVE_VERIFIED] Ticket refreshed | active={ref.active} | user_id={ref.user_id}")

        if not guest_only:
            print("\nStep 3/6: Account Login (operator-owned test account only)")
            print("  Credentials are read locally in this terminal and never logged or saved.")
            username = input("  Enter username or email (leave blank to skip account login): ").strip()
            if username:
                password = getpass.getpass("  Enter password (hidden): ")
                try:
                    # Single intentional login attempt; no automatic retries or brute-force.
                    authed = await client.auth.login(username, password)
                    del password
                    if authed.authenticated:
                        results["2_account_login"] = "LIVE_VERIFIED"
                        print(
                            f"[LIVE_VERIFIED] Authenticated | user_id={authed.user_id} "
                            f"| username={authed.username} | is_premium={authed.is_premium}"
                        )
                        online = await client.leaderboards.get_players_online_count()
                        print(f"[LIVE_VERIFIED] PublicReadOnly check (online players): {online}")

                        # Session restoration in-memory using a second client instance
                        tok = client.auth.state._session_token
                        if tok:
                            cfg2 = ClientConfig(auth=AuthConfig(device_id="live043", session_token=tok))
                            async with MinesweeperClient(cfg2) as restored_client:
                                r_info = await restored_client.auth.initialize()
                                if r_info.authenticated and r_info.user_id == authed.user_id:
                                    results["5_session_restoration"] = "LIVE_VERIFIED"
                                    print(f"[LIVE_VERIFIED] Session restored in new client | user_id={r_info.user_id}")
                        del tok
                except AuthorizationError as exc:
                    del password
                    msg = str(exc).lower()
                    if "two-factor" in msg:
                        results["4_two_factor_challenge"] = "LIVE_VERIFIED"
                        print("[LIVE_VERIFIED] 2FA challenge detected.")
                        print("  Note: minesweeper-sdk detects 2FA challenges safely, but interactive 2FA completion is not yet supported.")
                    else:
                        results["2_account_login"] = f"FAILED ({exc})"
                        print(f"[FAILED] Account login rejected: {exc}")

        print("\nStep 4/6: Connecting 'main' WebSocket role...")
        await client.connect_role("main")
        print(f"  Role 'main' connected={client.connection_status.roles['main'].connected}")

        print("\nStep 5/6: Logging out and closing all WebSocket connections...")
        await client.auth.logout()
        statuses = client.connection_status.roles
        if not client.auth.get_session_info().active and all(not s.connected for s in statuses.values()):
            results["7_logout_and_socket_close"] = "LIVE_VERIFIED"
            print("[LIVE_VERIFIED] Logged out; all role sockets closed and session state wiped.")

        print("\nStep 6/6: Re-initializing guest session after logout...")
        reinit = await client.auth.initialize()
        if reinit.active and reinit.guest:
            results["8_reinitialize_guest"] = "LIVE_VERIFIED"
            print(f"[LIVE_VERIFIED] Re-initialized guest | user_id={reinit.user_id} | guest={reinit.guest}")

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Interactive live authentication verification CLI for minesweeper-sdk")
    parser.add_argument("--guest-only", action="store_true", help="Run non-interactive guest lifecycle checks only")
    args = parser.parse_args()
    summary = asyncio.run(run_verification(guest_only=args.guest_only))
    print("\n=== Verification Matrix ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
