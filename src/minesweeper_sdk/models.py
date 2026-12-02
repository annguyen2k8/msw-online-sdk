"""Data models and safety classifications for minesweeper_sdk."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class SafetyClass(StrEnum):
    """Explicit safety classification for RPC controllers."""

    PUBLIC_READ_ONLY = "PublicReadOnly"
    SESSION_SCOPED = "SessionScoped"
    STATE_CHANGING = "StateChanging"
    SENSITIVE = "Sensitive"
    ADMINISTRATIVE = "Administrative"
    UNKNOWN = "Unknown"


@dataclass(frozen=True, slots=True)
class ControllerMetadata:
    """Metadata for a single WebSocket RPC controller from the protocol catalog."""

    controller: str
    role: str
    category: str
    communication_class: str
    mapping_completeness: str
    runtime_status: str
    confidence: str
    request_kind: str
    nullable_request: bool
    request_fields: dict[str, Any] = field(default_factory=dict)
    associated_event: str = "ApiEvent"
    skip_rate_limit: bool = False
    limited_functionality: bool = False
    closes_session: bool = False
    sensitive_request: bool = False
    safety_class: SafetyClass = SafetyClass.UNKNOWN
    is_safe_public: bool = False


@dataclass(frozen=True, slots=True)
class EventMetadata:
    """Metadata for a typed or protocol WebSocket event."""

    event_name: str
    category: str
    direction: str
    runtime_status: str
    minified_class: str | None = None
    correlation_id_behavior: str | None = None


@dataclass(frozen=True, slots=True)
class RoleStatus:
    """Connection status for a single server role."""

    role: str
    node: str | None
    connected: bool
    authorized: bool
    reconnect_attempts: int = 0


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    """Aggregate client connection and authorization status."""

    authorized: bool
    session_active: bool
    roles: dict[str, RoleStatus]


@dataclass(frozen=True, slots=True)
class ClientDiagnostics:
    """Lightweight, non-secret runtime observability snapshot for MinesweeperClient."""

    authorized: bool
    authenticated: bool
    session_active: bool
    active_roles: list[str]
    reconnect_counts: dict[str, int]
    pending_rpc_count: int
    event_subscriber_count: int
    events_dispatched: int
    events_dropped: int
    event_overflows: int
    profile_cache_size: int
    profile_cache_hits: int
    profile_cache_misses: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class CapabilitySummary:
    """SDK capability summary derived from loaded protocol metadata."""

    client_version: int
    total_controllers: int
    safe_public_controllers: int
    runtime_verified_controllers: int
    typed_events: int
    protocol_events: int
    roles: tuple[str, ...]
    live_session_active: bool


@dataclass(frozen=True, slots=True)
class RPCResponse:
    """Correlated RPC response returned by the dispatcher."""

    controller: str
    req_id: int
    event_name: str
    payload: Any


@dataclass(frozen=True, slots=True)
class PlayerSearchResult:
    """Public player summary returned by SearchUserWS."""

    id: int
    username: str | None
    country: str | None


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    """Public player profile returned by GetUserDetailDataWS (runtime-verified fields only)."""

    id: int
    username: str | None
    country: str | None = None
    info: str | None = None
    online: bool | None = None
    from_mobile: bool | None = None
    elite_at: str | None = None
    deleted_by: int | None = None
    user_stat: dict[str, Any] | None = None
    season_user_stat: dict[str, Any] | None = None
    all_talent_points: int | None = None
    tokens_used: dict[str, Any] | None = None
    time_results: Any | None = None
    eff_results: Any | None = None
    arena_results: Any | None = None
    no_user_stat_exp: Any | None = None
    custom_talent_data: Any | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert PlayerProfile to a JSON-compatible dictionary preserving None values."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PlayerStatistics:
    """Normalized all-time player statistics parsed from PlayerProfile.user_stat."""

    season: int | None = None
    score: int | None = None
    exp: int | None = None
    exp_all: int | None = None
    coins: int | None = None
    coins_all: int | None = None
    coins_season: int | None = None
    gems_all: int | None = None
    games: int | None = None
    wins_all: int | None = None
    time_all_ms: int | None = None
    bbbv_all: int | None = None
    arena_coins_all: int | None = None
    mastery_points: int | None = None
    ws_points: int | None = None
    time_points: int | None = None
    eff_points: int | None = None
    arena_points: int | None = None
    mmr: int | None = None
    score_rank: int | None = None
    mmr_rank: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SeasonStatistics:
    """Normalized seasonal player statistics parsed from PlayerProfile.season_user_stat."""

    season: int | None = None
    score: int | None = None
    exp: int | None = None
    coins_season: int | None = None
    games: int | None = None
    wins_all: int | None = None
    time_all_ms: int | None = None
    bbbv_all: int | None = None
    mastery_points: int | None = None
    ws_points: int | None = None
    time_points: int | None = None
    eff_points: int | None = None
    arena_points: int | None = None
    mmr: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class StatisticDifference:
    """Deterministic comparison of a single numeric statistic between two players."""

    field: str
    value_a: int | float
    value_b: int | float
    difference: int | float
    percent_difference: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PlayerComparison:
    """Comparison result between two PlayerProfile objects."""

    player_a_id: int
    player_b_id: int
    player_a_username: str | None
    player_b_username: str | None
    all_time: dict[str, StatisticDifference] = field(default_factory=dict)
    season: dict[str, StatisticDifference] = field(default_factory=dict)
    missing_fields: tuple[str, ...] = ()
    season_mismatch: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "player_a_id": self.player_a_id,
            "player_b_id": self.player_b_id,
            "player_a_username": self.player_a_username,
            "player_b_username": self.player_b_username,
            "all_time": {k: v.to_dict() for k, v in self.all_time.items()},
            "season": {k: v.to_dict() for k, v in self.season.items()},
            "missing_fields": list(self.missing_fields),
            "season_mismatch": self.season_mismatch,
        }


@dataclass(frozen=True, slots=True)
class TablePage:
    """Paginated response returned by verified Fetch*TableWS endpoints."""

    url: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    init_data: dict[str, Any] = field(default_factory=dict)
    count: int | None = None
    position: int | None = None
