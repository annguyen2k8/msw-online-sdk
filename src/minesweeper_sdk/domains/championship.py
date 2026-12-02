"""Championship domain service (independent from Arena and Events)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class ChampArenaStatus:
    """Championship arena status returned by GetChampArenaDataWS."""

    champ_type: Any
    level: int | None
    is_no_champ: bool
    active_arena_id: int | None
    cooldown: int | float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "champ_type": self.champ_type,
            "level": self.level,
            "is_no_champ": self.is_no_champ,
            "active_arena_id": self.active_arena_id,
            "cooldown": self.cooldown,
        }


class ChampionshipService:
    """Read-only championship and seasonal competition queries."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_all_championships(self, *, timeout: float | None = None) -> list[dict[str, Any]]:
        """Fetch championship standings and seasons via GetAllChampsWS."""
        resp = await self._client.call_rpc("GetAllChampsWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            champs = resp.payload.get("allChamps")
            if isinstance(champs, list):
                return [c for c in champs if isinstance(c, dict)]
        return []

    async def get_champ_arena_data(self, *, timeout: float | None = None) -> ChampArenaStatus | None:
        """Fetch championship arena status via GetChampArenaDataWS."""
        resp = await self._client.call_rpc("GetChampArenaDataWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return ChampArenaStatus(
                champ_type=p.get("champType"),
                level=p.get("level"),
                is_no_champ=bool(p.get("isNoChamp", False)),
                active_arena_id=p.get("activeArenaId"),
                cooldown=p.get("cooldown"),
            )
        return None

    async def check_champ_reward(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Check pending championship reward via CheckChampRewardWS."""
        resp = await self._client.call_rpc("CheckChampRewardWS", None, timeout=timeout)
        if resp is None or resp.event_name == "SkipEvent":
            return None
        return resp.payload if isinstance(resp.payload, dict) else None
