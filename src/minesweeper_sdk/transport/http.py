"""HTTP transport helpers for /authorize, /ping, and public build version discovery."""

import asyncio
import re
from typing import Any
from urllib.parse import urlencode

import aiohttp

from ..exceptions import AuthorizationError, TransportError

_INDEX_BUILD_RE = re.compile(r"(?:/js/)?index-(\d+)\.js")


def parse_client_build_version(html: str) -> int | None:
    """Extract the integer client build version from homepage HTML, or None."""
    match = _INDEX_BUILD_RE.search(html)
    if match is None:
        return None
    version = int(match.group(1))
    return version if version > 0 else None


class HttpBootstrapClient:
    """Non-destructive HTTP client for /authorize and /ping."""

    def __init__(self, base_url: str, user_agent: str, timeout: float = 15.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._user_agent = user_agent
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def authorize(
        self,
        session: aiohttp.ClientSession,
        *,
        session_token: str,
        device_id: str,
        fingerprint: str,
    ) -> dict[str, Any]:
        """Call GET /authorize and return parsed JSON without logging credentials."""
        if len(device_id) != 7:
            raise AuthorizationError("device_id must be exactly 7 characters")
        qs = urlencode({"s": session_token, "d": device_id, "f": fingerprint})
        url = f"{self._base_url}/authorize?{qs}"
        try:
            async with session.get(url, headers={"User-Agent": self._user_agent}, timeout=self._timeout) as resp:
                if resp.status != 200:
                    raise AuthorizationError(f"/authorize returned HTTP {resp.status}")
                ctype = resp.headers.get("Content-Type", "")
                if "application/json" not in ctype:
                    raise AuthorizationError(f"Unexpected /authorize content-type: {ctype}")
                data: dict[str, Any] = await resp.json()
                return data
        except aiohttp.ClientError as exc:
            raise TransportError(f"HTTP /authorize request failed: {exc}") from exc

    async def ping(self, session: aiohttp.ClientSession, host: str | None = None) -> bool:
        """Call GET /ping on base_url or a specific node host."""
        if host:
            scheme = "http" if host.endswith(".localhost") or host.startswith("127.0.0.1") or host == "localhost" else "https"
            target = f"{scheme}://{host}/ping"
        else:
            target = f"{self._base_url}/ping"
        try:
            async with session.get(target, headers={"User-Agent": self._user_agent}, timeout=self._timeout) as resp:
                text = await resp.text()
                return resp.status == 200 and text.strip() == "OK"
        except aiohttp.ClientError as exc:
            raise TransportError(f"HTTP /ping failed: {exc}") from exc

    async def fetch_client_build_version(self, session: aiohttp.ClientSession) -> int | None:
        """Fetch public homepage HTML and parse the active frontend build version safely."""
        if not hasattr(session, "get"):
            return None
        target = f"{self._base_url}/"
        timeout_s = min(self._timeout.total or 5.0, 5.0)
        try:
            async with session.get(
                target,
                headers={"User-Agent": self._user_agent},
                timeout=aiohttp.ClientTimeout(total=timeout_s),
            ) as resp:
                if resp.status != 200:
                    return None
                html = await resp.text()
                return parse_client_build_version(html)
        except (aiohttp.ClientError, asyncio.TimeoutError, AttributeError):
            return None
