"""Chat domain service (read-only contacts and push-event helpers)."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class ChatService:
    """Read-only chat contacts query (triggers ContactsEvent on chat1)."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_contacts(self, *, timeout: float | None = None) -> Any:
        """Fetch chat contacts via GetContactsWS on role='chat'."""
        resp = await self._client.call_rpc("GetContactsWS", None, timeout=timeout)
        return resp.payload if resp is not None else None
