"""Chat domain service (read-only contacts and push-event helpers)."""

from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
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

    async def init_chat(
        self,
        general_channels: list[int] | None = None,
        *,
        need_notes_channel: bool = False,
        timeout: float | None = None,
    ) -> None:
        """Initialize chat subscriptions via InitChatWS (fire-and-forget on role='chat')."""
        if general_channels is not None and (
            not isinstance(general_channels, list)
            or any(isinstance(ch, bool) or not isinstance(ch, int) for ch in general_channels)
        ):
            raise ValidationError("general_channels must be a list of ints or None")
        await self._client.call_rpc(
            "InitChatWS",
            {"generalChannels": list(general_channels or []), "needNotesChannel": bool(need_notes_channel)},
            expect_response=False,
            timeout=timeout,
        )
