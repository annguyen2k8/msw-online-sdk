"""Quests domain service (read-only)."""

from typing import TYPE_CHECKING, Any

from ..models import TablePage
from ._helpers import fetch_table_page

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class QuestsService:
    """Read-only quest state and paginated quest table queries."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_quests(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch active quests for the current session via GetQuestsWS."""
        resp = await self._client.call_rpc("GetQuestsWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def fetch_quest_table(
        self,
        *,
        user_id: int | None = None,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated quest history/table via FetchQuestTableWS."""
        uid = user_id if user_id is not None else (self._client.auth.state.user_id or 0)
        return await fetch_table_page(
            self._client,
            "FetchQuestTableWS",
            url="/quests",
            data_type=data_type,
            params={"userId": uid},
            limit=limit,
            offset=offset,
            timeout=timeout,
        )
