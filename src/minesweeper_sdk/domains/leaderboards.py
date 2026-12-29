"""Leaderboards and global statistics domain service."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ..models import TablePage
from ._helpers import fetch_table_page, require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class OnlinePlayersMap:
    """Global online player distribution by country from GetPlayersOnlineMapWS."""

    count: int | None
    countries: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"count": self.count, "countries": dict(self.countries)}


@dataclass(frozen=True, slots=True)
class ServerStats:
    """Per-node server statistics returned by GetServersStatsWS."""

    server: str
    stats: Any

    def to_dict(self) -> dict[str, Any]:
        return {"server": self.server, "stats": self.stats}


@dataclass(frozen=True, slots=True)
class MaintenanceStatus:
    """Scheduled maintenance timestamp returned by CheckMaintenanceWS."""

    maintenance_time: int | None

    def to_dict(self) -> dict[str, Any]:
        return {"maintenance_time": self.maintenance_time}


class LeaderboardsService:
    """Read-only global leaderboards, Hall of Fame, and online player tables."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_ranks_table(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch global rank distribution via GetRanksTableWS."""
        resp = await self._client.call_rpc("GetRanksTableWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_hof_table(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch Hall of Fame data via GetHofTableWS."""
        resp = await self._client.call_rpc("GetHofTableWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_players_online_count(self, *, timeout: float | None = None) -> int | None:
        """Fetch current online player count via GetPlayersOnlineCountWS."""
        resp = await self._client.call_rpc("GetPlayersOnlineCountWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            cnt = resp.payload.get("count")
            if isinstance(cnt, (int, float)) and not isinstance(cnt, bool):
                return int(cnt)
        return None

    async def fetch_players_online(
        self,
        *,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated online players table via FetchPlayersOnlineTableWS."""
        uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchPlayersOnlineTableWS",
            url="/players-online",
            data_type=data_type,
            params={"userId": uid},
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_best_players(
        self,
        *,
        season: int = 0,
        country: str = "",
        sort_by: str = "score",
        br_level: int | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/best-players",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated Best Players / Season Leaders table via FetchUserStatTableWS."""
        uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchUserStatTableWS",
            url=url,
            data_type=data_type,
            params={"userId": uid, "season": season, "country": country, "sortBy": sort_by, "brLevel": br_level},
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_best_results(
        self,
        *,
        level: int = 1,
        size_x: int = 9,
        size_y: int = 9,
        mines: int = 10,
        nf_only: int = 0,
        sort_by: str = "duration",
        season: int = 0,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/ranking",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated game ranking results via FetchBestResultTableWS."""
        uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchBestResultTableWS",
            url=url,
            data_type=data_type,
            params={
                "userId": uid,
                "level": level,
                "sizeX": size_x,
                "sizeY": size_y,
                "mines": mines,
                "nfOnly": nf_only,
                "sortBy": sort_by,
                "season": season,
            },
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def get_scores_table(
        self,
        *,
        level: int = 1,
        step: int = 1,
        season: int = 0,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch score conversion thresholds via GetScoresTableWS."""
        resp = await self._client.call_rpc(
            "GetScoresTableWS",
            {"level": level, "step": step, "season": season},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_players_online_map(self, *, timeout: float | None = None) -> OnlinePlayersMap | None:
        """Fetch online player counts grouped by country via GetPlayersOnlineMapWS."""
        resp = await self._client.call_rpc("GetPlayersOnlineMapWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            countries = p.get("countries")
            cnt = p.get("count")
            return OnlinePlayersMap(
                count=int(cnt) if isinstance(cnt, (int, float)) and not isinstance(cnt, bool) else None,
                countries=dict(countries) if isinstance(countries, dict) else {},
            )
        return None

    async def get_servers_stats(
        self,
        server: str = "main1",
        *,
        env: str = "prod",
        timeout: float | None = None,
    ) -> ServerStats | None:
        """Fetch server node health/load stats via GetServersStatsWS."""
        resp = await self._client.call_rpc(
            "GetServersStatsWS",
            {"env": env, "server": server},
            timeout=timeout,
        )
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return ServerStats(server=str(p.get("server", server)), stats=p.get("stats"))
        return None

    async def check_maintenance(self, *, timeout: float | None = None) -> MaintenanceStatus | None:
        """Check scheduled server maintenance time via CheckMaintenanceWS."""
        resp = await self._client.call_rpc("CheckMaintenanceWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            mt = resp.payload.get("maintenanceTime")
            return MaintenanceStatus(
                maintenance_time=int(mt) if isinstance(mt, (int, float)) and not isinstance(mt, bool) else None
            )
        return None

    async def get_stat_aggregate(
        self,
        user_id: int,
        *,
        season: int = 0,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch aggregate player statistics for a season via GetStatAggregateWS."""
        require_positive_int(user_id, "user_id")
        resp = await self._client.call_rpc(
            "GetStatAggregateWS",
            {"userId": user_id, "season": int(season)},
            timeout=timeout,
        )
        if resp and isinstance(resp.payload, dict):
            agg = resp.payload.get("aggregate")
            return agg if isinstance(agg, dict) else resp.payload
        return None

    async def get_rewards_table(
        self,
        *,
        season: int = 0,
        timeout: float | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch seasonal leaderboard rewards table via GetRewardsTableWS."""
        resp = await self._client.call_rpc(
            "GetRewardsTableWS",
            {"season": int(season)},
            timeout=timeout,
        )
        if resp and isinstance(resp.payload, dict):
            rewards = resp.payload.get("rewards")
            if isinstance(rewards, list):
                return [r for r in rewards if isinstance(r, dict)]
        return []

    async def check_season_reward(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Check pending season reward status via CheckSeasonRewardWS."""
        resp = await self._client.call_rpc("CheckSeasonRewardWS", None, timeout=timeout)
        if resp is None or resp.event_name == "SkipEvent":
            return None
        return resp.payload if isinstance(resp.payload, dict) else None

    async def fetch_user_worth_table(
        self,
        *,
        params: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/worth",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated user worth table via FetchUserWorthTableWS.

        Profile/leaderboards-related endpoint. Request/response field semantics are
        static-derived (not runtime-verified); table payload is preserved as TablePage.
        """
        return await fetch_table_page(
            self._client,
            "FetchUserWorthTableWS",
            url=url,
            data_type=data_type,
            params=dict(params or {}),
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_user_result_my_table(
        self,
        *,
        params: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/my-results",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated personal results table via FetchUserResultMyTableWS.

        Profile-related endpoint. Static-derived protocol metadata; no runtime-verified
        response field map. Table payload is preserved as TablePage.
        """
        return await fetch_table_page(
            self._client,
            "FetchUserResultMyTableWS",
            url=url,
            data_type=data_type,
            params=dict(params or {}),
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_user_result_news_table(
        self,
        *,
        params: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/news",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated user result news table via FetchUserResultNewsTableWS.

        Profile/leaderboards-related endpoint. Static-derived protocol metadata; no
        runtime-verified response field map. Table payload is preserved as TablePage.
        """
        return await fetch_table_page(
            self._client,
            "FetchUserResultNewsTableWS",
            url=url,
            data_type=data_type,
            params=dict(params or {}),
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_level_stat_table(
        self,
        *,
        params: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/statistics",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated level statistics table via FetchLevelStatTableWS."""
        return await fetch_table_page(
            self._client,
            "FetchLevelStatTableWS",
            url=url,
            data_type=data_type,
            params=dict(params or {}),
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_chat_message_table(
        self,
        *,
        params: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        url: str = "/chat",
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated chat message table via FetchChatMessageTableWS."""
        return await fetch_table_page(
            self._client,
            "FetchChatMessageTableWS",
            url=url,
            data_type=data_type,
            params=dict(params or {}),
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def get_game_series(
        self,
        game_id: int,
        category: str,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch game series data via GetGameSeriesWS."""
        require_positive_int(game_id, "game_id")
        if not str(category).strip():
            raise ValidationError("category must be non-empty")
        resp = await self._client.call_rpc(
            "GetGameSeriesWS",
            {"gameId": game_id, "category": str(category)},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None
