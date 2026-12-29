#!/usr/bin/env python3
"""Build a provenance-documented profile metadata catalog from a locale JS bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minesweeper_sdk.profile_metadata import (  # noqa: E402
    build_metadata_catalog_from_messages,
    parse_locale_messages_js,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=int, required=True, help="Frontend build number (e.g. 1089)")
    parser.add_argument("--locale", default="en", help="Locale code (default: en)")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output JSON path (default: src/minesweeper_sdk/data/profile_metadata_catalog.{locale}-{build}.json)",
    )
    parser.add_argument(
        "--from-file",
        type=Path,
        default=None,
        help="Read locale JS bundle from a local file instead of fetching from minesweeper.online",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    build = args.build
    locale = str(args.locale)
    if build < 1:
        raise SystemExit("--build must be >= 1")

    out_path = args.out or (SRC / "minesweeper_sdk" / "data" / f"profile_metadata_catalog.{locale}-{build}.json")
    rel_path = f"js/{locale}-{build}.js"
    url = f"https://minesweeper.online/{rel_path}"

    if args.from_file is not None:
        raw_bytes = args.from_file.read_bytes()
        source_asset = {
            "path": str(args.from_file),
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "bytes": len(raw_bytes),
        }
    else:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; minesweeper-sdk/metadata-catalog-builder)"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status != 200:
                raise SystemExit(f"Failed to fetch {url}: HTTP {resp.status}")
            raw_bytes = resp.read()
        source_asset = {
            "url": url,
            "path": rel_path,
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "bytes": len(raw_bytes),
        }

    messages = parse_locale_messages_js(raw_bytes.decode("utf-8"))
    catalog = build_metadata_catalog_from_messages(
        messages,
        build=str(build),
        locale=locale,
        source_assets=[source_asset],
        method=f"Extracted from window.messages in {source_asset['path']}; arena_ticket derived from _e.r171 formula; gem_variant from k.F77",
        constraints="Build- and locale-specific static localization labels; not runtime-verified against live API.",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(catalog.to_dict(), indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", suffix=".tmp", dir=out_path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_path, out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    print(
        f"Wrote {out_path} "
        f"(build={build}, locale={locale}, total_records={catalog.stats['total_records']}, "
        f"sha256={source_asset['sha256']}, bytes={source_asset['bytes']})"
    )
    print(json.dumps(catalog.stats["by_entity_type"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
