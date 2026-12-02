"""Configuration dataclasses for minesweeper_sdk."""

from dataclasses import dataclass, field
from pathlib import Path

from ._version import __version__
from .exceptions import ConfigError

CLIENT_BUILD_VERSION = 1064
DEFAULT_BASE_URL = "https://minesweeper.online"
DEFAULT_WS_PATH = "/mine-websocket"
DEFAULT_USER_AGENT = f"minesweeper-sdk/{__version__} (Python 3.14; aiohttp)"


def _default_protocol_root() -> Path:
    pkg_dir = Path(__file__).resolve().parent
    repo_root = pkg_dir.parent.parent
    if (repo_root / "protocol" / "controllers").is_dir():
        return repo_root
    bundled = pkg_dir / "_protocol_data"
    if (bundled / "protocol" / "controllers").is_dir():
        return bundled
    return repo_root


@dataclass(frozen=True, slots=True)
class ReconnectConfig:
    """Bounded exponential backoff settings for WebSocket reconnection."""

    enabled: bool = True
    initial_delay: float = 1.0
    max_delay: float = 5.0
    max_attempts: int = 5


@dataclass(frozen=True, slots=True)
class AuthConfig:
    """Explicit authorization configuration (never embeds live credentials)."""

    device_id: str | None = None
    session_token: str | None = None
    fingerprint: str = "en_0_1920_1080_1920_1080_1920_1080_1"
    auto_authorize: bool = False

    def __post_init__(self) -> None:
        if self.device_id is not None and len(self.device_id) != 7:
            raise ConfigError("device_id must be exactly 7 characters (verified /authorize requirement)")


@dataclass(frozen=True, slots=True)
class ClientConfig:
    """Top-level configuration for MinesweeperClient."""

    base_url: str = DEFAULT_BASE_URL
    ws_path: str = DEFAULT_WS_PATH
    client_version: int = CLIENT_BUILD_VERSION
    request_timeout: float = 10.0
    connect_timeout: float = 15.0
    rate_limit_interval: float = 0.125
    allow_state_changing: bool = False
    allow_unsafe_controllers: bool = False
    max_payload_bytes: int = 1_000_000
    profile_cache_ttl: float = 0.0
    protocol_root: Path = field(default_factory=_default_protocol_root)
    auth: AuthConfig = field(default_factory=AuthConfig)
    reconnect: ReconnectConfig = field(default_factory=ReconnectConfig)
    user_agent: str = DEFAULT_USER_AGENT
