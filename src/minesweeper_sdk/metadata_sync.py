"""Dynamic metadata catalog sync and disk caching for minesweeper_sdk."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from .profile_metadata import (
    _DEFAULT_CATALOG,
    LATEST_BUNDLED_CATALOG,
    MetadataCatalog,
    build_metadata_catalog_from_messages,
    load_latest_profile_metadata_catalog,
    load_profile_metadata_catalog,
    parse_locale_messages_js,
)
from .transport.http import SUPPORTED_LOCALES

logger = logging.getLogger("minesweeper_sdk.metadata_sync")


def default_metadata_cache_dir() -> Path:
    """Return the default disk cache directory for fetched metadata catalogs."""
    override = os.environ.get("MSW_METADATA_CACHE_DIR", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".cache" / "minesweeper-sdk" / "metadata"


def _safe_cache_filename(locale: str, build: int | str) -> str:
    """Validate locale/build and return a traversal-safe cache filename."""
    if not isinstance(locale, str) or locale not in SUPPORTED_LOCALES:
        raise ValueError(f"Unsupported locale {locale!r}; expected one of {sorted(SUPPORTED_LOCALES)}")
    if isinstance(build, bool):
        raise ValueError(f"Invalid build {build!r}; expected positive integer digits")
    build_str = str(build)
    if not build_str.isdigit() or int(build_str) < 1:
        raise ValueError(f"Invalid build {build!r}; expected positive integer digits")
    return f"profile_metadata_catalog.{locale}-{build_str}.json"


def load_cached_metadata_catalog(
    *,
    build: int | str,
    locale: str = "en",
    cache_dir: Path | None = None,
) -> MetadataCatalog | None:
    """Load a cached metadata catalog matching ``(build, locale)``, or ``None``."""
    filename = _safe_cache_filename(locale, build)
    base = Path(cache_dir) if cache_dir is not None else default_metadata_cache_dir()
    path = base / filename
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        catalog = MetadataCatalog.from_dict(raw)
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None
    if catalog.provenance.build != str(build) or catalog.provenance.locale != locale:
        return None
    return catalog


def save_cached_metadata_catalog(
    catalog: MetadataCatalog,
    *,
    cache_dir: Path | None = None,
) -> Path:
    """Atomically write ``catalog`` to the metadata cache directory."""
    filename = _safe_cache_filename(catalog.provenance.locale, catalog.provenance.build)
    base = Path(cache_dir) if cache_dir is not None else default_metadata_cache_dir()
    base.mkdir(parents=True, exist_ok=True)
    target = base / filename
    payload = json.dumps(catalog.to_dict(), indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{filename}.", suffix=".tmp", dir=base)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_path, target)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        raise
    return target


async def sync_metadata_catalog(
    http_client: Any,
    session: Any,
    *,
    build: int,
    locale: str = "en",
    cache_dir: Path | None = None,
    force_refresh: bool = False,
) -> MetadataCatalog:
    """Resolve a metadata catalog using bundled assets, disk cache, then public HTTP fetch.

    Falls back to the latest bundled English catalog on transient/offline HTTP failures.
    Always propagates ``asyncio.CancelledError``.
    """
    _safe_cache_filename(locale, build)
    build_str = str(build)

    if not force_refresh:
        for bundled_name in (LATEST_BUNDLED_CATALOG, _DEFAULT_CATALOG):
            bundled = load_profile_metadata_catalog(bundled_name)
            if bundled.provenance.build == build_str and bundled.provenance.locale == locale:
                return bundled

        cached = load_cached_metadata_catalog(build=build, locale=locale, cache_dir=cache_dir)
        if cached is not None:
            return cached

    try:
        text = await http_client.fetch_locale_messages_js(session, build=build, locale=locale)
        if isinstance(text, str) and text:
            raw_bytes = text.encode("utf-8")
            sha256 = hashlib.sha256(raw_bytes).hexdigest()
            base_url = str(getattr(http_client, "_base_url", "https://minesweeper.online")).rstrip("/")
            rel_path = f"js/{locale}-{build_str}.js"
            url = f"{base_url}/{rel_path}"
            messages = parse_locale_messages_js(text)
            catalog = build_metadata_catalog_from_messages(
                messages,
                build=build_str,
                locale=locale,
                source_assets=[
                    {
                        "url": url,
                        "path": rel_path,
                        "sha256": sha256,
                        "bytes": len(raw_bytes),
                    }
                ],
            )
            try:
                save_cached_metadata_catalog(catalog, cache_dir=cache_dir)
            except OSError:
                logger.debug("Failed to persist metadata catalog cache for %s-%s", locale, build_str, exc_info=True)
            return catalog
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.debug("Dynamic metadata sync failed for %s-%s; falling back to bundled catalog", locale, build_str, exc_info=True)

    return load_latest_profile_metadata_catalog()
