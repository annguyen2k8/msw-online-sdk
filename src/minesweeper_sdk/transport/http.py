"""HTTP transport helpers for /authorize, /ping, and public build version discovery."""

import asyncio
import re
from typing import Any
from urllib.parse import urlencode

import aiohttp

from ..exceptions import AuthorizationError, TransportError

# Frontend build assets are versioned as name-{build}.(js|css), e.g. index-1069.js.
SUPPORTED_LOCALES: frozenset[str] = frozenset({"en", "de", "ru", "pl", "es", "pt", "it", "fr", "cn", "tw", "ja", "ko"})

_ASSET_BUILD_RE = re.compile(
    r"""(?:src|href)\s*=\s*["'][^"']*?([A-Za-z0-9_-]+)-(\d+)\.(?:js|css)(?:[?#][^"']*)?["']""",
    re.IGNORECASE,
)
_INDEX_BUILD_RE = re.compile(r"(?:/js/)?index-(\d+)\.js", re.IGNORECASE)


def parse_client_build_version(html: str) -> int | None:
    """Extract frontend build version from homepage HTML.

    Prefers `index-{build}.js`. If no index script evidence exists, falls back
    to versioned assets only when there is sufficient consistent evidence:
    at least two versioned assets and all detected build numbers agree.
    Returns None on missing, insufficient, malformed, or inconsistent evidence.
    """
    if not isinstance(html, str) or not html:
        return None

    asset_versions: set[int] = set()
    index_versions: set[int] = set()
    versioned_asset_count = 0
    for m in _ASSET_BUILD_RE.finditer(html):
        try:
            ver = int(m.group(2))
        except (TypeError, ValueError):
            return None
        if ver < 1:
            return None
        versioned_asset_count += 1
        asset_versions.add(ver)
        if m.group(1).lower() == "index":
            index_versions.add(ver)

    # Backward-compatible fallback when assets are present without src/href quoting style.
    if not index_versions:
        for m in _INDEX_BUILD_RE.finditer(html):
            try:
                ver = int(m.group(1))
            except (TypeError, ValueError):
                return None
            if ver < 1:
                return None
            index_versions.add(ver)
            asset_versions.add(ver)
            versioned_asset_count += 1

    if index_versions:
        if len(index_versions) != 1:
            return None
        build = next(iter(index_versions))
        # If other versioned assets are present, they must agree with index build.
        if asset_versions and any(v != build for v in asset_versions):
            return None
        return build

    # No index evidence: only accept consistent multi-asset evidence.
    if versioned_asset_count < 2:
        return None
    if len(asset_versions) != 1:
        return None
    return next(iter(asset_versions))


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
        except asyncio.CancelledError:
            raise
        except TimeoutError as exc:
            raise TransportError("HTTP /authorize timed out") from exc
        except aiohttp.ClientError as exc:
            raise TransportError("HTTP /authorize request failed") from exc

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
        except asyncio.CancelledError:
            raise
        except TimeoutError as exc:
            raise TransportError("HTTP /ping timed out") from exc
        except aiohttp.ClientError as exc:
            raise TransportError("HTTP /ping request failed") from exc

    async def fetch_client_build_version(self, session: aiohttp.ClientSession) -> int | None:
        """Fetch public homepage HTML and parse the active frontend build version safely.

        Retries once with a neutral fallback User-Agent when the configured UA gets a
        200 response with insufficient/ambiguous build evidence (e.g. UA-filtered shell).
        """
        if not hasattr(session, "get"):
            return None
        target = f"{self._base_url}/"
        timeout_s = min(self._timeout.total or 5.0, 5.0)

        async def _fetch_with_ua(user_agent: str) -> tuple[int | None, bool]:
            try:
                async with session.get(
                    target,
                    headers={"User-Agent": user_agent},
                    timeout=aiohttp.ClientTimeout(total=timeout_s),
                ) as resp:
                    if resp.status != 200:
                        return None, False
                    html = await resp.text()
                    return parse_client_build_version(html), True
            except (TimeoutError, aiohttp.ClientError, AttributeError):
                return None, False

        parsed, ok = await _fetch_with_ua(self._user_agent)
        if parsed is not None or not ok:
            return parsed

        fallback_ua = "Mozilla/5.0 (compatible; minesweeper-sdk/build-discovery)"
        if self._user_agent == fallback_ua:
            return None
        parsed_fallback, _ = await _fetch_with_ua(fallback_ua)
        return parsed_fallback

    async def fetch_locale_messages_js(
        self,
        session: aiohttp.ClientSession,
        *,
        build: int,
        locale: str = "en",
    ) -> str | None:
        """Fetch public locale JS bundle ``/js/{locale}-{build}.js`` without auth/cookies."""
        if not isinstance(build, int) or isinstance(build, bool) or build < 1:
            raise ValueError(f"build must be a positive integer, got {build!r}")
        if not isinstance(locale, str) or locale not in SUPPORTED_LOCALES:
            raise ValueError(f"Unsupported locale {locale!r}; expected one of {sorted(SUPPORTED_LOCALES)}")
        if not hasattr(session, "get"):
            return None
        target = f"{self._base_url}/js/{locale}-{build}.js"
        timeout_s = min(self._timeout.total or 10.0, 10.0)
        try:
            async with session.get(
                target,
                headers={"User-Agent": self._user_agent},
                timeout=aiohttp.ClientTimeout(total=timeout_s),
            ) as resp:
                if resp.status != 200:
                    return None
                text = await resp.text()
                return text if text else None
        except asyncio.CancelledError:
            raise
        except (TimeoutError, aiohttp.ClientError, AttributeError):
            return None
