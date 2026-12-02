"""Opt-in local session credential persistence with restricted file permissions."""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path

from ..config import AuthConfig
from ..exceptions import AuthorizationError


@dataclass(frozen=True, slots=True)
class StoredSession:
    """Loaded opt-in session material with secret token redacted from repr/str."""

    device_id: str
    _session_token: str = field(repr=False)

    def __repr__(self) -> str:
        return f"StoredSession(device_id={self.device_id!r}, has_token={bool(self._session_token)})"

    def to_auth_config(self, *, auto_authorize: bool = False) -> AuthConfig:
        """Build an AuthConfig for restoring this session via GET /authorize."""
        return AuthConfig(
            device_id=self.device_id,
            session_token=self._session_token,
            auto_authorize=auto_authorize,
        )


def save_session_file(path: str | Path, *, device_id: str, session_token: str) -> Path:
    """Persist only device_id and session_token to a 0600-permission JSON file."""
    if len(device_id) != 7:
        raise AuthorizationError("device_id must be exactly 7 characters")
    if not session_token:
        raise AuthorizationError("Cannot save empty session_token")

    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"device_id": device_id, "session_token": session_token})

    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(target, 0o600)
        os.write(fd, payload.encode("utf-8"))
    finally:
        os.close(fd)
    return target


def load_session_file(path: str | Path) -> StoredSession:
    """Load opt-in session credentials from a local JSON file."""
    target = Path(path).expanduser()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        raise AuthorizationError(f"Failed to read session file: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise AuthorizationError("Invalid JSON in session file") from exc

    if not isinstance(raw, dict):
        raise AuthorizationError("Session file must contain a JSON object")
    device_id = raw.get("device_id")
    session_token = raw.get("session_token")
    if not isinstance(device_id, str) or len(device_id) != 7:
        raise AuthorizationError("Session file missing valid 7-character device_id")
    if not isinstance(session_token, str) or not session_token:
        raise AuthorizationError("Session file missing valid session_token")
    return StoredSession(device_id=device_id, _session_token=session_token)
