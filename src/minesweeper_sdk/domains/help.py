"""Help pages and community guides domain service."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class HelpPage:
    """Localized help page HTML returned by GetHelpPageWS."""

    page: str
    lang: str
    html: str


class HelpService:
    """Read-only localized help pages and guides."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_help_page(
        self,
        page: str = "gameplay",
        *,
        lang: str = "en",
        timeout: float | None = None,
    ) -> HelpPage | None:
        """Fetch localized help page content via GetHelpPageWS."""
        if not page.strip() or not lang.strip():
            raise ValidationError("page and lang must be non-empty strings")
        resp = await self._client.call_rpc(
            "GetHelpPageWS",
            {"lang": lang.strip(), "page": page.strip()},
            timeout=timeout,
        )
        if resp is None or not isinstance(resp.payload, dict):
            return None
        html = resp.payload.get("html")
        if not isinstance(html, str):
            return None
        return HelpPage(
            page=str(resp.payload.get("page", page)),
            lang=lang.strip(),
            html=html,
        )

    async def get_guides(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch community guides catalog via GetGuidesWS."""
        resp = await self._client.call_rpc("GetGuidesWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None
