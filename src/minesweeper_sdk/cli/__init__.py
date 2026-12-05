"""Official CLI package for minesweeper-sdk."""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    from .main import main as _main

    return _main(argv)
