"""Internal validation and paginated table helpers shared across domain services."""

from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ..models import TablePage

if TYPE_CHECKING:
    from ..client import MinesweeperClient


def require_positive_int(value: Any, name: str) -> int:
    """Validate that value is a positive int (excluding bool) and return it."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValidationError(f"{name} must be a positive integer")
    return value


async def fetch_table_page(
    client: "MinesweeperClient",
    controller: str,
    *,
    url: str,
    data_type: int,
    params: dict[str, Any],
    limit: int,
    offset: int,
    timeout: float | None = None,
) -> TablePage | None:
    """Validate pagination parameters, invoke a Fetch*TableWS RPC, and return TablePage."""
    if limit < 1 or offset < 0 or data_type not in (1, 2, 3):
        raise ValidationError("limit >= 1, offset >= 0, and data_type in (1, 2, 3) required")
    resp = await client.call_rpc(
        controller,
        {"url": url, "dataType": data_type, "params": params, "limit": limit, "offset": offset},
        timeout=timeout,
    )
    if resp is None or not isinstance(resp.payload, dict):
        return None
    p = resp.payload
    return TablePage(
        url=str(p.get("url", url)),
        rows=list(p.get("rows", [])),
        init_data=dict(p.get("initData", {})) if isinstance(p.get("initData"), dict) else {},
        count=p.get("count"),
        position=p.get("position"),
    )
