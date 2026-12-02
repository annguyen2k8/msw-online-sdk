"""Arena domain service (read-only)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..models import TablePage
from ._helpers import fetch_table_page, require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class ActiveArenaStatus:
    """Active arena state returned by CheckActiveArenaWS."""

    active_arena_id: int | None
    active_arena_expired: bool


class ArenaService:
    """Read-only arena status and paginated arena history queries."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def check_active_arena(self, *, timeout: float | None = None) -> ActiveArenaStatus | None:
        """Check whether the current session has an active arena via CheckActiveArenaWS."""
        resp = await self._client.call_rpc("CheckActiveArenaWS", None, timeout=timeout)
        if resp is None or not isinstance(resp.payload, dict):
            return None
        return ActiveArenaStatus(
            active_arena_id=resp.payload.get("activeArenaId"),
            active_arena_expired=bool(resp.payload.get("activeArenaExpired", False)),
        )

    async def fetch_arena_table(
        self,
        *,
        user_id: int | None = None,
        level: int = 0,
        arena_type: int = 0,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated arena table via FetchArenaTableWS."""
        uid = user_id if user_id is not None else (self._client.auth.state.user_id or 0)
        return await fetch_table_page(
            self._client,
            "FetchArenaTableWS",
            url="/arenas",
            data_type=data_type,
            params={"userId": uid, "level": level, "type": arena_type},
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def get_arena_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch current session arena tickets, bonuses, and bestPoints via GetArenaDataWS."""
        resp = await self._client.call_rpc("GetArenaDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_arena_detail(self, arena_id: int, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch details for a specific arena by ID via GetArenaDetailDataWS."""
        require_positive_int(arena_id, "arena_id")
        resp = await self._client.call_rpc("GetArenaDetailDataWS", {"arenaId": arena_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def fetch_arena_best_results(
        self,
        *,
        user_id: int | None = None,
        season: int = 0,
        country: str = "",
        arena_type: int = 0,
        arena_level: int = 0,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated arena best results via FetchArenaBestResultTableWS."""
        if user_id is not None:
            uid = require_positive_int(user_id, "user_id")
        else:
            uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchArenaBestResultTableWS",
            url="/best-players/arena",
            data_type=data_type,
            params={
                "userId": uid,
                "season": season,
                "country": country,
                "arenaType": arena_type,
                "arenaLevel": arena_level,
            },
            limit=limit,
            offset=offset,
            timeout=timeout,
        )
