"""Authorization lifecycle manager for /authorize, SignInWS, refresh, and logout."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
from pathlib import Path
import secrets
import string
from typing import Any

import aiohttp

from ..config import AuthConfig
from ..exceptions import AuthorizationError, ConnectionClosedError, RPCTimeoutError, SessionExpiredError, TransportError, TwoFactorRequiredError
from ..transport.http import HttpBootstrapClient
from .persistence import load_session_file, save_session_file
from .post_2fa import PendingPost2FAAuthorization
from .session import SessionInfo, SessionState, TwoFactorChallenge

logger = logging.getLogger("minesweeper_sdk.auth")

_DEVICE_ALPHABET = string.ascii_lowercase + string.digits


def generate_device_id() -> str:
    """Generate a valid 7-character device identifier matching client _di format."""
    return "".join(secrets.choice(_DEVICE_ALPHABET) for _ in range(7))


def _summarize_signin_errors(errors: Any) -> str | None:
    """Return a redacted, bounded diagnostic summary for SignInWS error payloads.

    Never includes credentials/tokens; includes only structural field names/codes
    observed in the error payload to avoid misclassifying validation events as
    credential failures.
    """
    try:
        if isinstance(errors, dict):
            parts: list[str] = []
            for k, v in errors.items():
                key = str(k)
                if isinstance(v, str):
                    parts.append(f"{key}:{v}")
                elif isinstance(v, list) and v and all(isinstance(x, str) for x in v):
                    parts.append(f"{key}:{','.join(v[:3])}")
                else:
                    parts.append(key)
            summary = "; ".join(parts[:6])
            return summary[:200] if summary else None
        if isinstance(errors, list):
            items = [str(x) for x in errors[:6] if isinstance(x, (str, int, float, bool))]
            summary = ", ".join(items)
            return summary[:200] if summary else "list"
        if isinstance(errors, str):
            return errors[:200]
    except Exception:
        return None
    return str(type(errors).__name__)


class AuthorizationManager:
    """Manages /authorize bootstrap, account login, ticket refresh, and logout."""

    def __init__(self, http_client: HttpBootstrapClient, auth_config: AuthConfig) -> None:
        self._http = http_client
        self._config = auth_config
        self.state = SessionState(device_id=auth_config.device_id or generate_device_id())
        self._http_session_getter: Callable[[], aiohttp.ClientSession] | None = None
        self._sign_in_sender: Callable[[str, str], Awaitable[dict[str, Any]]] | None = None
        self._user_2fa_sender: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None
        self._disconnect_all: Callable[[], Awaitable[None]] | None = None
        self._on_user_change: Callable[[], None] | None = None
        self._pending_2fa: TwoFactorChallenge | None = None
        self._pending_post_2fa_authorization: PendingPost2FAAuthorization | None = None
        self._auth_lock = asyncio.Lock()

    def bind_client_hooks(
        self,
        *,
        http_session_getter: Callable[[], aiohttp.ClientSession],
        sign_in_sender: Callable[..., Awaitable[dict[str, Any]]],
        disconnect_all: Callable[[], Awaitable[None]],
        on_user_change: Callable[[], None] | None = None,
        user_2fa_sender: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    ) -> None:
        """Bind client transport callbacks for initialize(), login(), refresh(), and logout()."""
        self._http_session_getter = http_session_getter
        self._sign_in_sender = sign_in_sender
        self._user_2fa_sender = user_2fa_sender
        self._disconnect_all = disconnect_all
        self._on_user_change = on_user_change

    @property
    def is_authenticated(self) -> bool:
        """True only when an authenticated account session (non-guest) is active."""
        return self.state.is_authenticated

    def get_session_info(self) -> SessionInfo:
        """Return a non-secret snapshot of the current session."""
        return self.state.to_info()

    def get_pending_2fa_challenge(self) -> TwoFactorChallenge | None:
        """Return the current pending 2FA challenge, or None if no challenge is active.

        The returned challenge redacts its raw token from repr/str. This is safe to
        inspect after an ambiguous verify timeout because the SDK does not auto-clear
        the challenge on ConnectionClosedError/RPCTimeoutError.
        """
        return self._pending_2fa

    def get_pending_post_2fa_authorization(self) -> dict[str, Any] | None:
        """Return redacted post-2FA HTTP authorize recovery state, if pending.

        This state exists when 2FA credentials were received but HTTP /authorize
        could not be confirmed. It never exposes credentials/tokens.
        """
        pending = self._pending_post_2fa_authorization
        return pending.to_safe_dict() if pending is not None else None

    def save_session(self, path: str | Path) -> Path:
        """Opt-in helper to persist authenticated device_id and session_token with 0600 permissions."""
        if not self.state.is_authenticated or not self.state.device_id or not self.state._session_token:
            raise AuthorizationError("Cannot save session: authentication has not completed")
        return save_session_file(
            path,
            device_id=self.state.device_id,
            session_token=self.state._session_token,
        )

    async def restore_session(self, path: str | Path) -> SessionInfo:
        """Restore an authenticated session from an opt-in session file without guest fallback."""
        if self._http_session_getter is None:
            raise AuthorizationError("AuthorizationManager is not bound to a client HTTP session")
        stored = load_session_file(path)
        async with self._auth_lock:
            try:
                if self._disconnect_all is not None:
                    await self._disconnect_all()
                await self.authorize(
                    self._http_session_getter(),
                    session_token=stored._session_token,
                    device_id=stored.device_id,
                )
                info = self.get_session_info()
                if not info.authenticated:
                    self.state.clear()
                    raise SessionExpiredError(
                        "Session token is expired or revoked; authenticated session could not be restored"
                    )
                logger.debug(
                    "Restored authenticated session via /authorize (user_id=%s, session_id=%s)",
                    info.user_id,
                    info.session_id,
                )
                return info
            except BaseException:
                self.state.clear()
                raise

    async def authorize(
        self,
        http_session: aiohttp.ClientSession,
        *,
        session_token: str | None = None,
        device_id: str | None = None,
    ) -> SessionState:
        """Perform GET /authorize and populate in-memory SessionState."""
        effective_device_id = device_id or self.state.device_id or generate_device_id()
        if len(effective_device_id) != 7:
            raise AuthorizationError("device_id must be exactly 7 characters")

        tok = session_token if session_token is not None else (self.state._session_token or self._config.session_token or "")
        data = await self._http.authorize(
            http_session,
            session_token=tok,
            device_id=effective_device_id,
            fingerprint=self._config.fingerprint,
        )
        if data.get("ban"):
            raise AuthorizationError("Session authorization rejected: account/IP ban flag present")

        ticket = data.get("ticket")
        session_tok = data.get("session")
        if not ticket or not session_tok:
            raise AuthorizationError("/authorize response missing ticket or session")

        prev_uid = self.state.user_id
        raw_user = data.get("user")
        user_obj: dict[str, Any] = raw_user if isinstance(raw_user, dict) else {}
        new_uid = data.get("userId")
        self.state.device_id = effective_device_id
        self.state.user_id = new_uid
        self.state.username = user_obj.get("username")
        self.state.session_id = data.get("sessionId")
        self.state._session_token = session_tok
        self.state._ticket = ticket
        self.state.ticket_expires_at_ms = data.get("ticketExpiresAt")
        self.state.is_new_user = bool(data.get("isNewUser", False))
        self.state.is_premium = data.get("isPremium")
        self.state.is_pro = data.get("isPro")
        self.state.revoked = False
        if prev_uid != new_uid and self._on_user_change is not None:
            self._on_user_change()
        return self.state

    async def initialize(self) -> SessionInfo:
        """Initialize a guest or configured session via GET /authorize."""
        if self._http_session_getter is None:
            raise AuthorizationError("AuthorizationManager is not bound to a client HTTP session")
        async with self._auth_lock:
            await self.authorize(self._http_session_getter())
            return self.get_session_info()

    async def refresh(self) -> SessionInfo:
        """Refresh the current session ticket via GET /authorize using the active session token."""
        if self._http_session_getter is None:
            raise AuthorizationError("AuthorizationManager is not bound to a client HTTP session")
        async with self._auth_lock:
            if not self.state._session_token:
                raise SessionExpiredError("Cannot refresh: no active session token")
            await self.authorize(self._http_session_getter(), session_token=self.state._session_token)
            return self.get_session_info()

    async def login(
        self,
        username_or_email: str,
        password: str,
        *,
        timeout: float | None = None,
    ) -> SessionInfo:
        """Authenticate an operator account via SignInWS without logging credentials."""
        if not username_or_email.strip() or not password:
            raise AuthorizationError("username_or_email and password must be non-empty")
        if self._sign_in_sender is None or self._http_session_getter is None or self._disconnect_all is None:
            raise AuthorizationError("AuthorizationManager is not bound to a MinesweeperClient")

        async with self._auth_lock:
            self._pending_2fa = None
            if not self.state.is_active:
                await self.authorize(self._http_session_getter())

            try:
                payload = await self._sign_in_sender(username_or_email.strip(), password, timeout=timeout)
            except TypeError as exc:
                # Backward compatibility for legacy 2-arg senders.
                if "unexpected keyword argument" not in str(exc) or "timeout" not in str(exc):
                    raise
                payload = await self._sign_in_sender(username_or_email.strip(), password)
            if not isinstance(payload, dict):
                raise AuthorizationError("Unexpected SignInWS response format")
            if isinstance(payload.get("auth"), dict):
                challenge = TwoFactorChallenge.from_payload(payload["auth"])
                if not challenge._token:
                    raise AuthorizationError("Two-factor authentication challenge did not include a token")
                self._pending_2fa = challenge
                logger.debug(
                    "SignInWS returned 2FA challenge (purpose=%s, stage=%s, main_node=%s)",
                    challenge.purpose,
                    challenge.stage,
                    self.state.main_node,
                )
                raise TwoFactorRequiredError(
                    "Account requires two-factor authentication (2FA)",
                    challenge=challenge,
                )
            if payload.get("auth"):
                raise AuthorizationError("Account requires two-factor authentication (2FA)")
            if payload.get("errors"):
                errors = payload.get("errors")
                detail = _summarize_signin_errors(errors)
                if detail:
                    raise AuthorizationError(f"SignInWS login rejected ({detail})")
                raise AuthorizationError("SignInWS login rejected")

            creds = payload.get("credentials")
            if not isinstance(creds, dict) or not creds.get("session") or not creds.get("ticket"):
                raise AuthorizationError("SignInWS response missing session credentials")

            return await self._apply_credentials_and_authorize(creds)

    async def complete_2fa(
        self,
        code: str,
        *,
        challenge: TwoFactorChallenge | None = None,
        timeout: float | None = None,
    ) -> SessionInfo:
        """Complete a pending two-factor authentication challenge via User2faWS."""
        normalized_code = code.strip()
        if not normalized_code or not normalized_code.isdigit() or len(normalized_code) != 6:
            raise AuthorizationError("2FA verification code must be a 6-digit numeric code")
        if self._user_2fa_sender is None or self._http_session_getter is None or self._disconnect_all is None:
            raise AuthorizationError("AuthorizationManager is not bound to a MinesweeperClient with 2FA support")

        async with self._auth_lock:
            active_challenge = challenge or self._pending_2fa
            if active_challenge is None or not active_challenge._token:
                raise AuthorizationError("No active two-factor authentication challenge")
            if active_challenge.consumed:
                raise AuthorizationError("Two-factor authentication challenge has already been consumed")
            if active_challenge.is_expired:
                self._pending_2fa = None
                raise AuthorizationError("Two-factor authentication challenge has expired")

            if not self.state.is_active:
                logger.debug("Base session inactive before User2faWS; re-authorizing guest session while preserving 2FA challenge")
                await self.authorize(self._http_session_getter())

            try:
                logger.debug("Sending User2faWS verify on main_node=%s", self.state.main_node)
                try:
                    payload = await self._user_2fa_sender(
                        {"action": "verify", "token": active_challenge._token, "code": normalized_code},
                        timeout=timeout,
                    )
                except TypeError as exc:
                    # Backward compatibility for legacy 1-arg senders.
                    if "unexpected keyword argument" not in str(exc) or "timeout" not in str(exc):
                        raise
                    payload = await self._user_2fa_sender(
                        {"action": "verify", "token": active_challenge._token, "code": normalized_code}
                    )
            except asyncio.CancelledError:
                active_challenge.consumed = True
                self._pending_2fa = None
                self.state.clear()
                logger.debug("User2faWS verify cancelled; cleared session state and pending 2FA challenge")
                raise
            except (ConnectionClosedError, RPCTimeoutError, TransportError) as exc:
                # Never auto-resubmit an OTP after an ambiguous network failure or timeout.
                logger.debug("User2faWS verify interrupted (%s); OTP will not be resubmitted automatically", type(exc).__name__)
                raise

            if not isinstance(payload, dict):
                raise AuthorizationError("Unexpected User2faWS response format")

            if isinstance(payload.get("auth"), dict):
                updated = TwoFactorChallenge.from_payload(payload["auth"])
                active_challenge.consumed = True
                self._pending_2fa = updated
                err_msg = payload.get("error")
                raise TwoFactorRequiredError(
                    str(err_msg) if err_msg else "Two-factor authentication requires an additional step",
                    challenge=updated,
                )

            if payload.get("error"):
                raise AuthorizationError(f"2FA verification failed: {payload['error']}")

            creds = payload.get("credentials")
            if not isinstance(creds, dict) or not creds.get("session") or not creds.get("ticket"):
                raise AuthorizationError("User2faWS response missing session credentials")

            active_challenge.consumed = True
            self._pending_2fa = None
            return await self._apply_credentials_and_authorize(creds, source="2fa")

    async def resend_2fa(
        self,
        *,
        challenge: TwoFactorChallenge | None = None,
        timeout: float | None = None,
    ) -> TwoFactorChallenge:
        """Request a resend of the current two-factor authentication code via User2faWS."""
        if self._user_2fa_sender is None or self._http_session_getter is None:
            raise AuthorizationError("AuthorizationManager is not bound to a MinesweeperClient with 2FA support")

        async with self._auth_lock:
            active_challenge = challenge or self._pending_2fa
            if active_challenge is None or not active_challenge._token:
                raise AuthorizationError("No active two-factor authentication challenge")
            if active_challenge.consumed:
                raise AuthorizationError("Two-factor authentication challenge has already been consumed")
            if active_challenge.is_expired:
                self._pending_2fa = None
                raise AuthorizationError("Two-factor authentication challenge has expired")

            if not self.state.is_active:
                logger.debug("Base session inactive before User2faWS resend; re-authorizing guest session")
                await self.authorize(self._http_session_getter())

            try:
                payload = await self._user_2fa_sender(
                    {"action": "resend", "token": active_challenge._token},
                    timeout=timeout,
                )
            except TypeError as exc:
                # Backward compatibility for legacy 1-arg senders.
                if "unexpected keyword argument" not in str(exc) or "timeout" not in str(exc):
                    raise
                payload = await self._user_2fa_sender(
                    {"action": "resend", "token": active_challenge._token}
                )
            if not isinstance(payload, dict):
                raise AuthorizationError("Unexpected User2faWS response format")
            if payload.get("error"):
                raise AuthorizationError(f"2FA resend failed: {payload['error']}")
            if isinstance(payload.get("auth"), dict):
                updated = TwoFactorChallenge.from_payload(payload["auth"])
                active_challenge.consumed = True
                self._pending_2fa = updated
                return updated
            return active_challenge

    def _set_pending_post_2fa_authorization(self, creds: dict[str, Any], *, source: str, reason: str) -> PendingPost2FAAuthorization:
        pending = PendingPost2FAAuthorization(source=source, _credentials=dict(creds), reason=reason)
        self._pending_post_2fa_authorization = pending
        logger.debug(
            "Post-2FA HTTP authorization pending (source=%s, reason=%s, session_id=%s)",
            source,
            reason,
            pending.session_id,
        )
        return pending

    async def _apply_credentials_and_authorize(self, creds: dict[str, Any], *, source: str = "login") -> SessionInfo:
        """Apply credentials and bootstrap HTTP /authorize with recoverable post-2FA state."""
        assert self._disconnect_all is not None
        assert self._http_session_getter is not None
        await self._disconnect_all()
        self.state.apply_credentials(creds)

        try:
            await self.authorize(self._http_session_getter(), session_token=self.state._session_token)
        except asyncio.CancelledError:
            if source == "2fa":
                self._set_pending_post_2fa_authorization(creds, source=source, reason="authorize_cancelled")
                self.state.clear()
            else:
                self.state.clear()
            raise
        except (TransportError, asyncio.TimeoutError, TimeoutError, AuthorizationError, SessionExpiredError) as exc:
            if source == "2fa":
                reason = "authorize_timeout" if isinstance(exc, (asyncio.TimeoutError, TimeoutError, TransportError)) and "timed out" in str(exc).lower() else "authorize_failed"
                self._set_pending_post_2fa_authorization(creds, source=source, reason=reason)
                self.state.clear()
                raise
            self.state.clear()
            raise
        except BaseException:
            if source == "2fa":
                self._set_pending_post_2fa_authorization(creds, source=source, reason="authorize_failed")
                self.state.clear()
            else:
                self.state.clear()
            raise

        self._pending_post_2fa_authorization = None
        return self.get_session_info()

    async def retry_post_2fa_authorization(self) -> SessionInfo:
        """Retry HTTP /authorize for pending post-2FA credentials without resubmitting OTP."""
        if self._http_session_getter is None or self._disconnect_all is None:
            raise AuthorizationError("AuthorizationManager is not bound to a MinesweeperClient")

        async with self._auth_lock:
            pending = self._pending_post_2fa_authorization
            if pending is None:
                raise AuthorizationError("No pending post-2FA authorization to retry")
            return await self._apply_credentials_and_authorize(pending.credentials(), source="2fa")

    async def logout(self) -> None:
        """Close all WebSocket connections and wipe in-memory session state."""
        async with self._auth_lock:
            if self._disconnect_all is not None:
                await self._disconnect_all()
            self.close()

    def handle_authorized_event(self, payload: Any) -> None:
        """Process server-emitted 'authorized' event payload."""
        if not isinstance(payload, dict):
            return
        ticket = payload.get("ticket")
        if isinstance(ticket, str) and ticket:
            self.state.update_ticket(
                session_id=payload.get("sessionId"),
                ticket=ticket,
                expires_at_ms=payload.get("ticketExpiresAt"),
            )

    def handle_session_revoked(self, payload: Any) -> None:
        """Process 'session_revoked' event and clear session if applicable."""
        if isinstance(payload, dict):
            sid = payload.get("sessionId")
            reason = payload.get("reason")
            if sid == self.state.session_id and reason != 1:
                self.state.clear()
                self.state.revoked = True
                raise SessionExpiredError("Session was revoked by server")

    def close(self) -> None:
        """Clear all in-memory authorization material."""
        self._pending_2fa = None
        self._pending_post_2fa_authorization = None
        self.state.clear()

    def abort_post_2fa_authorization(self) -> None:
        """Explicitly discard pending post-2FA authorization recovery state."""
        self._pending_post_2fa_authorization = None
