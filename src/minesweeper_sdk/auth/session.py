"""In-memory session state management with strict secret redaction."""

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class SessionInfo:
    """Non-secret public snapshot of the current session state."""

    active: bool
    authenticated: bool
    guest: bool
    user_id: int | None
    username: str | None
    device_id: str | None
    ticket_expires_at_ms: int | None
    expired: bool
    revoked: bool
    is_premium: bool | None
    is_pro: bool | None
    main_node: str | None
    hint_node: str | None
    session_id: int | None = None


@dataclass(slots=True)
class SessionState:
    """Holds transient in-memory session and ticket state without exposing secrets in repr."""

    device_id: str | None = None
    user_id: int | None = None
    username: str | None = None
    session_id: int | None = None
    _session_token: str | None = field(default=None, repr=False)
    _ticket: str | None = field(default=None, repr=False)
    ticket_expires_at_ms: int | None = None
    is_new_user: bool = False
    is_premium: bool | None = None
    is_pro: bool | None = None
    revoked: bool = False

    def __repr__(self) -> str:
        return (
            f"SessionState(active={self.is_active}, authenticated={self.is_authenticated}, "
            f"user_id={self.user_id}, main_node={self.main_node!r}, revoked={self.revoked})"
        )

    @property
    def is_active(self) -> bool:
        return bool(self._session_token and self._ticket and not self.revoked and not self.is_expired)

    @property
    def is_authenticated(self) -> bool:
        return bool(self.is_active and self.username)

    @property
    def is_guest(self) -> bool:
        return bool(self.is_active and not self.username)

    @property
    def is_expired(self) -> bool:
        if self.ticket_expires_at_ms is None:
            return False
        return int(time.time() * 1000) >= self.ticket_expires_at_ms

    @property
    def main_node(self) -> str | None:
        if self.user_id is None:
            return None
        return f"main{1 + (self.user_id % 10)}"

    @property
    def hint_node(self) -> str | None:
        if self.user_id is None:
            return None
        return f"hint{1 + (self.user_id % 4)}"

    def auth_handshake_payload(self) -> dict[str, str]:
        """Return the Socket.IO CONNECT auth dict for internal transport use only."""
        return {
            "ticket": self._ticket or "",
            "session": self._session_token or "",
        }

    def apply_credentials(self, credentials: dict[str, Any]) -> None:
        """Apply credentials object returned by SignInWS / User2faWS."""
        sess = credentials.get("session")
        tkt = credentials.get("ticket")
        if isinstance(sess, str) and sess:
            self._session_token = sess
        if isinstance(tkt, str) and tkt:
            self._ticket = tkt
        if credentials.get("sessionId") is not None:
            self.session_id = credentials.get("sessionId")
        if credentials.get("ticketExpiresAt") is not None:
            self.ticket_expires_at_ms = credentials.get("ticketExpiresAt")
        self.revoked = False

    def update_ticket(self, *, session_id: int | None, ticket: str, expires_at_ms: int | None) -> None:
        if session_id is not None and self.session_id is not None and session_id != self.session_id:
            return
        if expires_at_ms is not None and self.ticket_expires_at_ms is not None and expires_at_ms < self.ticket_expires_at_ms:
            return
        self._ticket = ticket
        self.ticket_expires_at_ms = expires_at_ms

    def to_info(self) -> SessionInfo:
        """Return a safe, non-secret SessionInfo snapshot."""
        return SessionInfo(
            active=self.is_active,
            authenticated=self.is_authenticated,
            guest=self.is_guest,
            user_id=self.user_id,
            username=self.username,
            device_id=self.device_id,
            ticket_expires_at_ms=self.ticket_expires_at_ms,
            expired=self.is_expired,
            revoked=self.revoked,
            is_premium=self.is_premium,
            is_pro=self.is_pro,
            main_node=self.main_node,
            hint_node=self.hint_node,
            session_id=self.session_id,
        )

    def clear(self) -> None:
        """Explicitly wipe in-memory session tokens and tickets."""
        self._session_token = None
        self._ticket = None
        self.session_id = None
        self.ticket_expires_at_ms = None
        self.user_id = None
        self.username = None
        self.is_premium = None
        self.is_pro = None
        self.revoked = False


@dataclass(slots=True)
class TwoFactorChallenge:
    """In-memory two-factor authentication challenge returned by SignInWS/User2faWS.

    The raw challenge token is redacted from ``repr()`` and ``str()``.
    """

    purpose: str
    email: str | None = None
    stage: int | None = None
    expires_at_ms: int | None = None
    resend_at_ms: int | None = None
    _token: str = field(default="", repr=False)
    consumed: bool = False

    def __repr__(self) -> str:
        return (
            f"TwoFactorChallenge(purpose={self.purpose!r}, email={self.email!r}, "
            f"stage={self.stage!r}, expires_at_ms={self.expires_at_ms!r}, "
            f"consumed={self.consumed!r})"
        )

    @property
    def is_expired(self) -> bool:
        if self.expires_at_ms is None:
            return False
        return int(time.time() * 1000) >= self.expires_at_ms

    @property
    def can_resend(self) -> bool:
        if self.resend_at_ms is None:
            return True
        return int(time.time() * 1000) >= self.resend_at_ms

    def to_safe_dict(self) -> dict[str, Any]:
        """Return redacted challenge metadata without the raw challenge token."""
        return {
            "purpose": self.purpose,
            "email": self.email,
            "stage": self.stage,
            "expires_at_ms": self.expires_at_ms,
            "resend_at_ms": self.resend_at_ms,
            "consumed": self.consumed,
            "is_expired": self.is_expired,
            "can_resend": self.can_resend,
        }

    @classmethod
    def from_payload(cls, auth: dict[str, Any]) -> TwoFactorChallenge:
        token = auth.get("token")
        stage = auth.get("stage")
        expires_at = auth.get("expiresAt")
        resend_at = auth.get("resendAt")
        return cls(
            purpose=str(auth.get("purpose") or "login"),
            email=str(auth["email"]) if auth.get("email") is not None else None,
            stage=int(stage) if isinstance(stage, (int, float)) and not isinstance(stage, bool) else None,
            expires_at_ms=(
                int(expires_at) if isinstance(expires_at, (int, float)) and not isinstance(expires_at, bool) else None
            ),
            resend_at_ms=(
                int(resend_at) if isinstance(resend_at, (int, float)) and not isinstance(resend_at, bool) else None
            ),
            _token=str(token) if isinstance(token, str) else "",
        )
