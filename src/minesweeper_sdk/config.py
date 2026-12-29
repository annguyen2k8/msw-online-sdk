"""Configuration dataclasses for minesweeper_sdk."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ._version import __version__
from .exceptions import ConfigError
from .write_policy import WritePolicyConfig

CLIENT_BUILD_VERSION = 1089
DEFAULT_BASE_URL = "https://minesweeper.online"
DEFAULT_WS_PATH = "/mine-websocket"
DEFAULT_USER_AGENT = f"minesweeper-sdk/{__version__} (Python 3.14; aiohttp)"
ServerSelectionMode = Literal["auto", "manual", "preferred", "best"]
ServerProbeKind = Literal["http_ping", "ws_handshake"]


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
class ServerSelectionConfig:
    """Server selection behavior aligned with frontend-observed semantics.

    Notes:
    - `auto` is accepted as alias for `_best`/geo-ranked selection.
    - `probe_kind` defaults to `http_ping` per frontend `ps.h39` (`GET /ping`, 6s, body OK).
    - `ws_handshake` is kept as an explicit diagnostic/alternative probe, not frontend default.
    - Session portability across servers is UNKNOWN; reinitialization must be controlled.
    """

    mode: ServerSelectionMode = "auto"
    preferred_server: str | None = None
    probe_timeout: float = 6.0
    probe_kind: ServerProbeKind = "http_ping"
    best_stagger_seconds: float = 5.0
    dialog_stagger_seconds: float = 0.1
    max_probe_concurrency: int = 8
    environment: Literal["production", "development"] = "production"
    base_domain: str = "minesweeper.online"
    persist_preference: bool = False
    preference_file: str | Path | None = None

    def __post_init__(self) -> None:
        if self.probe_timeout <= 0:
            raise ConfigError("probe_timeout must be > 0")
        if self.best_stagger_seconds < 0:
            raise ConfigError("best_stagger_seconds must be >= 0")
        if self.dialog_stagger_seconds < 0:
            raise ConfigError("dialog_stagger_seconds must be >= 0")
        if self.max_probe_concurrency < 1:
            raise ConfigError("max_probe_concurrency must be >= 1")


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
    write_policy: WritePolicyConfig | None = None
    max_payload_bytes: int = 1_000_000
    profile_cache_ttl: float = 0.0
    auto_resolve_client_version: bool = True
    protocol_root: Path = field(default_factory=_default_protocol_root)
    auth: AuthConfig = field(default_factory=AuthConfig)
    reconnect: ReconnectConfig = field(default_factory=ReconnectConfig)
    server_selection: ServerSelectionConfig = field(default_factory=ServerSelectionConfig)
    user_agent: str = DEFAULT_USER_AGENT
