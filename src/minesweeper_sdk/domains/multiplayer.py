"""Multiplayer PvP status and active duel domain service."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class PvpStatus:
    """Session-scoped PvP status returned by GetPvpDataWS."""

    active_duel_id: int | None
    active_lobby_code: str | None
    active_server: str | None
    mmr: int | None


@dataclass(frozen=True, slots=True)
class ActiveDuel:
    """Active duel metadata returned by GetActiveDuelWS."""

    active_duel_id: int | None
    active_lobby_code: str | None
    active_server: str | None


class MultiplayerService:
    """Read-only multiplayer status and duel state queries."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_pvp_data(self, *, timeout: float | None = None) -> PvpStatus | None:
        """Fetch current session's PvP status and MMR via GetPvpDataWS."""
        resp = await self._client.call_rpc("GetPvpDataWS", None, timeout=timeout)
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p: dict[str, Any] = resp.payload
        return PvpStatus(
            active_duel_id=p.get("activeDuelId"),
            active_lobby_code=p.get("activeLobbyCode"),
            active_server=p.get("activeServer"),
            mmr=p.get("mmr"),
        )

    async def get_active_duel(self, *, timeout: float | None = None) -> ActiveDuel | None:
        """Fetch active duel state via GetActiveDuelWS."""
        resp = await self._client.call_rpc("GetActiveDuelWS", None, timeout=timeout)
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p: dict[str, Any] = resp.payload
        return ActiveDuel(
            active_duel_id=p.get("activeDuelId"),
            active_lobby_code=p.get("activeLobbyCode"),
            active_server=p.get("activeServer"),
        )

    async def get_duel_info(self, duel_id: int, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch public/session duel metadata via GetDuelInfoWS."""
        require_positive_int(duel_id, "duel_id")
        resp = await self._client.call_rpc("GetDuelInfoWS", {"duelId": duel_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_lobby_data(self, code: str, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch PvP lobby metadata by invite/lobby code via GetLobbyDataWS."""
        if not code.strip():
            raise ValidationError("code must be non-empty")
        resp = await self._client.call_rpc("GetLobbyDataWS", {"code": code.strip()}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_pvp_game_data(self, game_id: int, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch PvP game details by gameId via GetPvpGameDataWS."""
        require_positive_int(game_id, "game_id")
        resp = await self._client.call_rpc("GetPvpGameDataWS", {"gameId": game_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def sync_lobby_state(self, code: str, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Synchronize and fetch PvP lobby state by code via SyncLobbyStateWS."""
        if not isinstance(code, str) or not code.strip():
            raise ValidationError("code must be a non-empty string")
        resp = await self._client.call_rpc("SyncLobbyStateWS", {"code": code.strip()}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None
