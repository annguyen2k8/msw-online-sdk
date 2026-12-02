"""Player search, profile, batch lookup, and comparison domain service."""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..models import PlayerComparison, PlayerProfile, PlayerSearchResult
from ..stats import compare_players

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class PlayerService:
    """Domain wrapper delegating to MinesweeperClient player APIs."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def search(
        self,
        name: str,
        *,
        limit: int = 10,
        exact: bool = False,
        timeout: float | None = None,
    ) -> list[PlayerSearchResult]:
        return await self._client.search_players(name, limit=limit, exact=exact, timeout=timeout)

    async def get_profile(
        self,
        user_id: int,
        *,
        timeout: float | None = None,
        use_cache: bool = True,
    ) -> PlayerProfile | None:
        return await self._client.get_player_profile(user_id, timeout=timeout, use_cache=use_cache)

    async def get_profiles(
        self,
        user_ids: Sequence[int],
        *,
        max_concurrency: int = 3,
        timeout: float | None = None,
        use_cache: bool = True,
        return_exceptions: bool = False,
    ) -> list[PlayerProfile | None | BaseException]:
        return await self._client.get_player_profiles(
            user_ids,
            max_concurrency=max_concurrency,
            timeout=timeout,
            use_cache=use_cache,
            return_exceptions=return_exceptions,
        )

    @staticmethod
    def compare(profile_a: PlayerProfile, profile_b: PlayerProfile) -> PlayerComparison:
        return compare_players(profile_a, profile_b)
