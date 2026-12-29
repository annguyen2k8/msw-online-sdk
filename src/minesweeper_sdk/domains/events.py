"""Events domain service (read-only)."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class EventsService:
    """Read-only seasonal event queries."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_event_shop_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch current event shop slots, resourceType, and bonuses via GetEventShopDataWS."""
        resp = await self._client.call_rpc("GetEventShopDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_all_events(self, *, timeout: float | None = None) -> list[dict[str, Any]]:
        """Fetch seasonal event catalog and standings via GetAllEventsWS."""
        resp = await self._client.call_rpc("GetAllEventsWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            evs = resp.payload.get("allEvents")
            if isinstance(evs, list):
                return [e for e in evs if isinstance(e, dict)]
        return []

    async def get_convert_log(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch event resource conversion history via GetConvertLogWS."""
        resp = await self._client.call_rpc("GetConvertLogWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_wheel_data(
        self,
        *,
        init_render: bool = True,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch event wheel data via GetWheelDataWS."""
        resp = await self._client.call_rpc(
            "GetWheelDataWS",
            {"initRender": bool(init_render)},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None
