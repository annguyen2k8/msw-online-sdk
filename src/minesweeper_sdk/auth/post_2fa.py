"""In-memory recoverable state for post-2FA authorization bootstrap."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PendingPost2FAAuthorization:
    """Holds credentials received after 2FA when HTTP /authorize is unconfirmed.

    Credentials are stored in-memory only and redacted from repr/str.
    """

    source: str
    _credentials: dict[str, Any] = field(repr=False)
    reason: str = "authorize_unconfirmed"

    def __repr__(self) -> str:
        return (
            f"PendingPost2FAAuthorization(source={self.source!r}, "
            f"reason={self.reason!r}, pending=True)"
        )

    @property
    def session_id(self) -> int | None:
        sid = self._credentials.get("sessionId")
        return sid if isinstance(sid, int) and not isinstance(sid, bool) else None

    @property
    def ticket_expires_at_ms(self) -> int | None:
        val = self._credentials.get("ticketExpiresAt")
        return val if isinstance(val, int) and not isinstance(val, bool) else None

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "pending": True,
            "source": self.source,
            "reason": self.reason,
            "session_id": self.session_id,
            "ticket_expires_at_ms": self.ticket_expires_at_ms,
        }

    def credentials(self) -> dict[str, Any]:
        return dict(self._credentials)
