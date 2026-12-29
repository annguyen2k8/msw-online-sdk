"""System shop domain service (distinct from P2P Marketplace)."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..client import MinesweeperClient


class ShopService:
    """Read-only system shop catalog and pricing queries."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_shop_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch system shop slots, Minecoin/Honor prices, and limits via GetShopDataWS."""
        resp = await self._client.call_rpc("GetShopDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def check_special_offers(self, *, timeout: float | None = None) -> Any:
        """Check active special offers via CheckSpecialOffersWS."""
        resp = await self._client.call_rpc("CheckSpecialOffersWS", None, timeout=timeout)
        return resp.payload if resp is not None else None

    async def get_billing_init_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch session-scoped billing initialization data via InitBillingWS."""
        resp = await self._client.call_rpc("InitBillingWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None
