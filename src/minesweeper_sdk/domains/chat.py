"""Chat domain service (read-only contacts and push-event helpers)."""

from typing import TYPE_CHECKING, Any

from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class ChatService:
    """Read-only chat contacts query (triggers ContactsEvent on chat1)."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_contacts(self, *, timeout: float | None = None) -> Any:
        """Fetch chat contacts via GetContactsWS on role='chat'."""
        resp = await self._client.call_rpc("GetContactsWS", None, timeout=timeout)
        return resp.payload if resp is not None else None

    async def load_more_messages(
        self,
        channel_id: int,
        from_message_id: int,
        *,
        timeout: float | None = None,
    ) -> None:
        """Request older chat messages via LoadMoreWS (fire-and-forget; emits ChatLoadMoreEvent)."""
        require_positive_int(channel_id, "channel_id")
        require_positive_int(from_message_id, "from_message_id")
        await self._client.call_rpc(
            "LoadMoreWS",
            {"channelId": channel_id, "fromMessageId": from_message_id},
            expect_response=False,
            timeout=timeout,
        )
