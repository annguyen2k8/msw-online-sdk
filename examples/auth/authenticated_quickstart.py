"""Interactive authenticated quickstart for minesweeper-sdk (supports 2FA & opt-in session restore)."""

import argparse
import asyncio
import getpass
import json
import logging
import os
from pathlib import Path

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    AuthorizedWaitTimeoutError,
    ClientConfig,
    ConnectionClosedError,
    MinesweeperClient,
    MinesweeperSDKError,
    RPCTimeoutError,
    SessionExpiredError,
    SessionInfo,
    TransportError,
    TwoFactorRequiredError,
)


def _configure_logging(debug: bool) -> None:
    if debug:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )


async def _run_authenticated_checks(
    client: MinesweeperClient, info: SessionInfo
) -> None:
    print("Authentication completed.")
    print(
        f"User: {info.username} (user_id={info.user_id}, session_id={info.session_id}, "
        f"premium={info.is_premium}, main={info.main_node}, hint={info.hint_node})"
    )

    online = await client.leaderboards.get_players_online_count()
    print(f"Players online: {online}")

    refreshed = await client.auth.refresh()
    print(
        f"Ticket refreshed; active={refreshed.active}, "
        f"session_id={refreshed.session_id}, expired={refreshed.expired}"
    )

    user_id = info.user_id
    if user_id:
        profile = await client.get_player_profile(user_id)
        if profile is not None:
            print(json.dumps(profile.to_dict(), indent=2))
        else:
            print(f"Player profile {user_id} was not found.")

    await client.auth.logout()
    print(f"Logged out; authenticated={client.auth.is_authenticated}")


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Interactive authenticated quickstart for minesweeper-sdk."
    )
    parser.add_argument(
        "--debug", action="store_true", help="Enable sanitized SDK auth debug logs."
    )
    parser.add_argument(
        "--auth-timeout",
        type=float,
        default=30.0,
        help="Timeout in seconds for auth RPCs (login/2FA verify). Defaults to 30.0.",
    )
    parser.add_argument(
        "--restore-session",
        type=Path,
        default=None,
        help="Opt-in path to restore an authenticated session via MinesweeperClient.from_session_file() without login/OTP.",
    )
    parser.add_argument(
        "--game-server",
        type=str,
        default=None,
        help="Optional selectable game server preference (_best or node id). Applied as preference only unless --apply-game-server.",
    )
    parser.add_argument(
        "--apply-game-server",
        action="store_true",
        help="Apply selected game server context (controlled reinit/reconnect only; no fake RPC, session portability UNKNOWN).",
    )
    parser.add_argument(
        "--session-file",
        type=Path,
        default=None,
        help="Opt-in path to save/restore session credentials (never auto-created).",
    )
    parser.add_argument(
        "--save-session",
        action="store_true",
        help="Opt-in flag to persist device_id and session_token (0600) to --session-file after login.",
    )
    args = parser.parse_args()
    _configure_logging(args.debug or os.environ.get("MSW_DEBUG") == "1")

    restore_path = args.restore_session
    if restore_path is not None:
        try:
            client = await MinesweeperClient.from_session_file(
                restore_path,
                game_server=args.game_server,
                apply_server=args.apply_game_server,
            )

        except SessionExpiredError as exc:
            print(f"Session expired or revoked (no guest fallback): {exc}")
            return
        except AuthorizationError as exc:
            print(f"Could not restore session file: {exc}")
            return
        except MinesweeperSDKError as exc:
            print(f"Session restoration failed: {exc}")
            return
        async with client:
            if args.game_server:
                print(
                    f"Game server preference: {client.server_preference} (selected={client.selected_game_server}, resolved={client.resolved_game_instance})"
                )
            await _run_authenticated_checks(client, client.auth.get_session_info())
        return

    cfg = ClientConfig(auth=AuthConfig(device_id="demo001"))
    async with MinesweeperClient(cfg) as client:
        if args.game_server:
            decision = await client.set_game_server(
                args.game_server, apply=args.apply_game_server
            )
            print(
                f"Game server preference: {client.server_preference} (selected={decision.selected_node}, resolved={decision.resolved_instance}, fallback_required={decision.fallback_required})"
            )
        info = None
        if args.session_file and args.session_file.exists():
            try:
                info = await client.auth.restore_session(args.session_file)
                print("Restored authenticated session from opt-in session file.")
            except AuthorizationError as exc:
                print(
                    f"Saved session could not be restored ({exc}); proceeding to interactive login."
                )

        if info is None:
            username = (await asyncio.to_thread(input, "Username or email: ")).strip()
            password = await asyncio.to_thread(getpass.getpass, "Password (hidden): ")
            verify_timeout = args.auth_timeout
            try:
                try:
                    info = await client.auth.login(
                        username, password, timeout=verify_timeout
                    )
                except TwoFactorRequiredError as exc:
                    target = exc.challenge.email or "your registered email"
                    print(
                        f"Two-factor authentication required (purpose={exc.challenge.purpose}, "
                        f"target={target})."
                    )
                    while True:
                        code = await asyncio.to_thread(
                            getpass.getpass,
                            "Enter 6-digit 2FA verification code (hidden): ",
                        )
                        try:
                            info = await client.auth.complete_2fa(
                                code, timeout=verify_timeout
                            )
                            break
                        except (RPCTimeoutError, ConnectionClosedError) as exc2:
                            pending = client.auth.get_pending_2fa_challenge()
                            err_kind = (
                                "timed out"
                                if isinstance(exc2, RPCTimeoutError)
                                else "closed"
                            )
                            print(
                                f"Verification request {err_kind} before server confirmation. "
                                "The outcome is unconfirmed and the OTP was not automatically resubmitted."
                            )
                            if (
                                pending is None
                                or pending.consumed
                                or pending.is_expired
                            ):
                                print(
                                    "The 2FA challenge is no longer recoverable in this process; please start login again."
                                )
                                return
                            choice = (
                                (
                                    await asyncio.to_thread(
                                        input,
                                        "Recovery options: [r]etry same code, [n]ew code, [q]uit (no resend/submit): ",
                                    )
                                )
                                .strip()
                                .lower()
                            )
                            if choice == "r":
                                continue
                            if choice == "n":
                                continue
                            print(
                                "No OTP was resubmitted. You can restart login later if needed."
                            )
                            return
                        except (
                            TransportError,
                            TimeoutError,
                        ) as exc2:
                            pending_authz = (
                                client.auth.get_pending_post_2fa_authorization()
                            )
                            if pending_authz is not None:
                                print(
                                    "2FA credentials were received, but HTTP authorization outcome is unconfirmed. "
                                    "The OTP was not resubmitted."
                                )
                                choice = (
                                    (
                                        await asyncio.to_thread(
                                            input,
                                            "Recovery options: [a]uthorize retry (no OTP), [q]uit: ",
                                        )
                                    )
                                    .strip()
                                    .lower()
                                )
                                if choice == "a":
                                    try:
                                        info = await client.auth.retry_post_2fa_authorization()
                                        break
                                    except (
                                        TransportError,
                                        RPCTimeoutError,
                                        ConnectionClosedError,
                                        TimeoutError,
                                    ) as retry_exc:
                                        print(
                                            f"Authorization retry failed/unconfirmed: {type(retry_exc).__name__}"
                                        )
                                        continue
                                print(
                                    "No OTP was resubmitted. Authorization remains unconfirmed."
                                )
                                return
                            print(
                                f"Authorization request failed/unconfirmed: {type(exc2).__name__}"
                            )
                            return
                        finally:
                            del code
            except (
                RPCTimeoutError,
                ConnectionClosedError,
                AuthorizedWaitTimeoutError,
                TransportError,
                TimeoutError,
            ) as exc:
                if isinstance(exc, (RPCTimeoutError, TimeoutError)) or (
                    isinstance(exc, TransportError) and "timed out" in str(exc).lower()
                ):
                    err_kind = "timed out"
                elif isinstance(exc, AuthorizedWaitTimeoutError):
                    err_kind = "did not complete authorization"
                elif isinstance(exc, TransportError):
                    err_kind = "failed due to transport error"
                else:
                    err_kind = "closed"
                print(
                    f"Authentication request {err_kind} before server confirmation. "
                    "The outcome is unconfirmed; do not automatically retry credentials/OTP blindly."
                )
                return
            except AuthorizationError as exc:
                msg = str(exc)
                if "expired" in msg.lower():
                    print(
                        "Challenge expired. Please run login again to request a new 2FA challenge."
                    )
                else:
                    print(f"Server rejected verification: {msg}")
                return
            except MinesweeperSDKError as exc:
                print(f"Authentication failed: {exc}")
                return
            finally:
                del password

        if not client.auth.is_authenticated or not info.authenticated:
            print("Authentication did not complete: session is not authenticated.")
            return

        if args.save_session and args.session_file:
            saved_path = client.auth.save_session(args.session_file)
            print(f"Saved opt-in session credentials (0600) to {saved_path}")

        await _run_authenticated_checks(client, info)


if __name__ == "__main__":
    asyncio.run(main())
