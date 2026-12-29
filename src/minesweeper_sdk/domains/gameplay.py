"""Gameplay and board configuration domain service (read-only verified)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class BoardDifficulty:
    """Difficulty and 3BV statistics returned by GetDifficultyWS."""

    level: int
    size_x: int
    size_y: int
    mines: int
    is_duel_ng: bool
    avg_3bv: float | None = None
    min_3bv: int | None = None
    difficulty: float | None = None
    win_rate: float | None = None
    ticket_rate: int | None = None


@dataclass(frozen=True, slots=True)
class MinesLimit:
    """Board dimension and mine count limits returned by GetMinesLimitWS."""

    width: int
    height: int
    mines: int


class GameplayService:
    """Read-only gameplay metadata and board configuration helpers."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_difficulty(
        self,
        *,
        level: int = 4,
        size_x: int = 16,
        size_y: int = 16,
        mines: int = 40,
        is_duel_ng: bool = False,
        timeout: float | None = None,
    ) -> BoardDifficulty | None:
        """Fetch board difficulty and 3BV metrics via GetDifficultyWS."""
        if size_x < 1 or size_y < 1 or mines < 1:
            raise ValidationError("size_x, size_y, and mines must be >= 1")
        resp = await self._client.call_rpc(
            "GetDifficultyWS",
            {"level": level, "sizeX": size_x, "sizeY": size_y, "mines": mines, "isDuelNg": is_duel_ng},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p: dict[str, Any] = resp.payload
        return BoardDifficulty(
            level=int(p.get("level", level)),
            size_x=int(p.get("sizeX", size_x)),
            size_y=int(p.get("sizeY", size_y)),
            mines=int(p.get("mines", mines)),
            is_duel_ng=bool(p.get("isDuelNg", is_duel_ng)),
            avg_3bv=p.get("avg3bv"),
            min_3bv=p.get("min3bv"),
            difficulty=p.get("difficulty"),
            win_rate=p.get("winRate"),
            ticket_rate=p.get("ticketRate"),
        )

    async def get_mines_limit(
        self,
        *,
        size_x: int = 16,
        size_y: int = 16,
        mines: int = 40,
        timeout: float | None = None,
    ) -> MinesLimit | None:
        """Fetch clamped/validated board dimensions and mines via GetMinesLimitWS."""
        resp = await self._client.call_rpc(
            "GetMinesLimitWS",
            {"sizeX": size_x, "sizeY": size_y, "mines": mines},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p = resp.payload
        return MinesLimit(
            width=int(p.get("width", size_x)),
            height=int(p.get("height", size_y)),
            mines=int(p.get("mines", mines)),
        )

    async def request_watchers(
        self,
        game_id: int,
        *,
        node: str | None = None,
        timeout: float | None = None,
    ) -> None:
        """Request watchers for a game via GetWatchersWS (fire-and-forget; emits GameWatchersEvent)."""
        require_positive_int(game_id, "game_id")
        await self._client.call_rpc(
            "GetWatchersWS",
            {"g": game_id},
            node=node,
            expect_response=False,
            timeout=timeout,
        )

    async def get_guesses(
        self,
        game_id: int,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch solver guesses for a game via GetGuessesWS (build 1089, role='hint')."""
        require_positive_int(game_id, "game_id")
        resp = await self._client.call_rpc("GetGuessesWS", {"gameId": game_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_win_chance(
        self,
        game_id: int,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch win probability for a game via GetWinChanceWS (build 1089, role='hint')."""
        require_positive_int(game_id, "game_id")
        resp = await self._client.call_rpc("GetWinChanceWS", {"gameId": game_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def analyse_board(
        self,
        game_id: int,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Analyse a board state via AnalyseBoardWS (role='hint')."""
        require_positive_int(game_id, "game_id")
        resp = await self._client.call_rpc("AnalyseBoardWS", {"gameId": game_id}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None
