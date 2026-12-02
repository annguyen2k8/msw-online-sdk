"""Marketplace pricing, listings, and exchange domain service (read-only verified)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ..models import TablePage
from ._helpers import fetch_table_page, require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class MarketPrice:
    """Market price lookup result from GetMarketPriceWS."""

    item_type: str
    price: int | float | None


@dataclass(frozen=True, slots=True)
class EstimatedPrice:
    """Estimated item price result from GetEstPriceWS."""

    item_type: str
    price: int | float | None
    coin_class: str


@dataclass(frozen=True, slots=True)
class EconomyOverview:
    """Global economy metrics returned by GetEconomyDataWS."""

    item_values: Any
    item_values_yesterday: Any
    market_cap: int | float | None
    market_cap_yesterday: int | float | None
    worth_last_day: int | float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_values": self.item_values,
            "item_values_yesterday": self.item_values_yesterday,
            "market_cap": self.market_cap,
            "market_cap_yesterday": self.market_cap_yesterday,
            "worth_last_day": self.worth_last_day,
        }


class MarketplaceService:
    """Read-only marketplace pricing, trade listings, and exchange queries."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_market_price(
        self,
        item_type: str,
        *,
        cat1: int = 0,
        cat2: int = 0,
        cat3: int = 0,
        cat4: int = 0,
        timeout: float | None = None,
    ) -> MarketPrice | None:
        """Fetch current market price for an itemType via GetMarketPriceWS."""
        if not str(item_type).strip():
            raise ValidationError("item_type must be non-empty")
        resp = await self._client.call_rpc(
            "GetMarketPriceWS",
            {"cat1": cat1, "cat2": cat2, "cat3": cat3, "cat4": cat4, "itemType": str(item_type)},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p: dict[str, Any] = resp.payload
        return MarketPrice(item_type=str(p.get("itemType", item_type)), price=p.get("price"))

    async def get_estimated_price(
        self,
        item_type: str,
        *,
        coin_class: str = "",
        timeout: float | None = None,
    ) -> EstimatedPrice | None:
        """Fetch estimated item price via GetEstPriceWS."""
        if not str(item_type).strip():
            raise ValidationError("item_type must be non-empty")
        resp = await self._client.call_rpc(
            "GetEstPriceWS",
            {"itemType": str(item_type), "coinClass": coin_class},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        p: dict[str, Any] = resp.payload
        return EstimatedPrice(
            item_type=str(p.get("itemType", item_type)),
            price=p.get("price"),
            coin_class=str(p.get("coinClass", coin_class)),
        )

    async def get_items_price(
        self,
        items: dict[str, int],
        *,
        coins: int = 0,
        is_essence_price: bool = False,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch aggregate valuation for items + coins via GetItemsPriceWS."""
        uid = self._client.auth.state.user_id or 0
        resp = await self._client.call_rpc(
            "GetItemsPriceWS",
            {"userId": uid, "coins": coins, "items": items, "isEssencePrice": is_essence_price},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_economy_data(self, *, timeout: float | None = None) -> EconomyOverview | None:
        """Fetch global marketplace economy metrics via GetEconomyDataWS."""
        resp = await self._client.call_rpc("GetEconomyDataWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return EconomyOverview(
                item_values=p.get("itemValues"),
                item_values_yesterday=p.get("itemValuesYesterday"),
                market_cap=p.get("marketCap"),
                market_cap_yesterday=p.get("marketCapYesterday"),
                worth_last_day=p.get("worthLastDay"),
            )
        return None

    async def get_trade_detail(
        self,
        trade_id: int,
        *,
        visit: bool = False,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch details for a specific trade listing via GetTradeDetailDataWS."""
        require_positive_int(trade_id, "trade_id")
        resp = await self._client.call_rpc(
            "GetTradeDetailDataWS",
            {"tradeId": trade_id, "tradeDetailVisit": visit},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_exchange_detail(self, exchange_id: int, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch details for a specific exchange listing via GetExchangeDetailDataWS."""
        require_positive_int(exchange_id, "exchange_id")
        resp = await self._client.call_rpc(
            "GetExchangeDetailDataWS",
            {"exchangeId": exchange_id},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def fetch_trades(
        self,
        *,
        sort_by: str = "itemPrice",
        trade_type: int = 1,
        is_my_sales: bool = True,
        cat1: int = 0,
        cat2: int = 0,
        cat3: int = 0,
        eq_quality: int = 0,
        eq_gem: int = 0,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated marketplace trade listings via FetchTradeTableWS."""
        uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchTradeTableWS",
            url="/marketplace",
            data_type=data_type,
            params={
                "userId": uid,
                "sortBy": sort_by,
                "type": trade_type,
                "isMySales": is_my_sales,
                "cat1": cat1,
                "cat2": cat2,
                "cat3": cat3,
                "eqQuality": eq_quality,
                "eqGem": eq_gem,
            },
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def fetch_exchanges(
        self,
        *,
        exchange_type: int = 1,
        limit: int = 10,
        offset: int = 0,
        data_type: int = 3,
        timeout: float | None = None,
    ) -> TablePage | None:
        """Fetch paginated marketplace exchanges via FetchExchangeTableWS."""
        uid = self._client.auth.state.user_id or 0
        return await fetch_table_page(
            self._client,
            "FetchExchangeTableWS",
            url="/exchanges",
            data_type=data_type,
            params={"userId": uid, "type": exchange_type},
            limit=limit,
            offset=offset,
            timeout=timeout,
        )

    async def check_exchanges_exist(self, *, timeout: float | None = None) -> bool | None:
        """Check if exchanges exist for the current session via CheckExchangesExistWS."""
        resp = await self._client.call_rpc("CheckExchangesExistWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict) and "exchangesExist" in resp.payload:
            return bool(resp.payload["exchangesExist"])
        return None

    async def check_success_exchanges(self, *, timeout: float | None = None) -> int | None:
        """Check completed exchange count via CheckSuccessExchangesWS."""
        resp = await self._client.call_rpc("CheckSuccessExchangesWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            cnt = resp.payload.get("count")
            if isinstance(cnt, (int, float)) and not isinstance(cnt, bool):
                return int(cnt)
        return None

    async def check_success_trades(self, *, timeout: float | None = None) -> int | None:
        """Check completed trade count via CheckSuccessTradesWS."""
        resp = await self._client.call_rpc("CheckSuccessTradesWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            cnt = resp.payload.get("count")
            if isinstance(cnt, (int, float)) and not isinstance(cnt, bool):
                return int(cnt)
        return None
