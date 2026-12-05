"""Terminal styling helpers for msw-sdk CLI.

Centralized ANSI color support with NO_COLOR / non-TTY safety.
No external dependencies.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from typing import Any

ANSI_RESET = "\x1b[0m"

# Canonical equipment rarity palette (HEX source of truth).
EQUIPMENT_RARITY_COLORS: dict[str, str] = {
    "common": "#4ADE80",
    "rare": "#38BDF8",
    "unique": "#C084FC",
    "legendary": "#FBBF24",
    "perfect": "#FB7185",
}

# Verified rarity/model-code mapping (build 1064 evidence / help page reference).
RARITY_BY_PREFIX: dict[str, str] = {
    "C": "common",
    "R": "rare",
    "U": "unique",
    "L": "legendary",
    "P": "perfect",
}
RARITY_LABELS: dict[str, str] = {
    "common": "Common",
    "rare": "Rare",
    "unique": "Unique",
    "legendary": "Legendary",
    "perfect": "Perfect",
}
EQUIPMENT_TYPE_BY_PREFIX: dict[str, str] = {
    "E": "Engine",
    "H": "Hull",
    "T": "Torpedoes",
    "R": "Radar",
    "S": "Sonar",
}

# Semantic colors (HEX source of truth). Chosen to avoid colliding with rarity meaning.
SEMANTIC_COLORS: dict[str, str] = {
    "identity": "#7DD3FC",      # calm cyan
    "rank": "#F59E0B",          # warm amber
    "achievement": "#34D399",   # green-teal (distinct from common rarity use by label context)
    "performance": "#A5B4FC",   # soft indigo
    "league": "#F97316",        # orange
    "value": "#E5E7EB",         # near-white
    "label": "#9CA3AF",         # muted gray
    "unknown": "#9CA3AF",       # muted gray
    "positive": "#86EFAC",      # soft green
    "negative": "#FCA5A5",      # soft red
    "neutral": "#D1D5DB",       # light gray
    "resource": "#93C5FD",      # soft blue
    "heading": "#F3F4F6",       # bright neutral
    "muted": "#6B7280",         # dim
}

# Standard xterm 256-color palette.
_ANSI16 = [
    (0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0),
    (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229),
    (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0),
    (92, 92, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
]
_CUBE_LEVELS = [0, 95, 135, 175, 215, 255]


def _xterm256_palette() -> dict[int, tuple[int, int, int]]:
    pal: dict[int, tuple[int, int, int]] = {}
    for i, rgb in enumerate(_ANSI16):
        pal[i] = rgb
    for r in range(6):
        for g in range(6):
            for b in range(6):
                idx = 16 + 36 * r + 6 * g + b
                pal[idx] = (_CUBE_LEVELS[r], _CUBE_LEVELS[g], _CUBE_LEVELS[b])
    for i in range(24):
        v = 8 + i * 10
        pal[232 + i] = (v, v, v)
    return pal


_XTERM256 = _xterm256_palette()


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"invalid hex color: {hex_color!r}")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def nearest_ansi256(hex_color: str) -> int:
    r, g, b = hex_to_rgb(hex_color)
    best_idx = 0
    best_dist: int | None = None
    for idx, (pr, pg, pb) in _XTERM256.items():
        dist = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx


@dataclass(frozen=True)
class ColorSpec:
    name: str
    hex: str
    ansi256: int

    @classmethod
    def from_hex(cls, name: str, hex_color: str) -> ColorSpec:
        return cls(name=name, hex=hex_color.upper(), ansi256=nearest_ansi256(hex_color))

    @property
    def rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.hex)


def _build_color_map(values: dict[str, str]) -> dict[str, ColorSpec]:
    return {k: ColorSpec.from_hex(k, v) for k, v in values.items()}


RARITY_COLOR_SPECS = _build_color_map(EQUIPMENT_RARITY_COLORS)
SEMANTIC_COLOR_SPECS = _build_color_map(SEMANTIC_COLORS)


class Style:
    """Color/style renderer with safe fallback behavior."""

    def __init__(self, *, enabled: bool, truecolor: bool = True) -> None:
        self.enabled = enabled
        self.truecolor = truecolor

    @classmethod
    def from_env(cls, *, stream: Any = None, force: bool | None = None) -> Style:
        if force is not None:
            enabled = force
        else:
            stream = sys.stdout if stream is None else stream
            is_tty = bool(getattr(stream, "isatty", lambda: False)())
            no_color = "NO_COLOR" in os.environ
            term = (os.environ.get("TERM") or "").lower()
            enabled = is_tty and (not no_color) and term != "dumb"
        colorterm = (os.environ.get("COLORTERM") or "").lower()
        truecolor = "truecolor" in colorterm or "24bit" in colorterm
        # Fallback: 256-color when truecolor is not advertised.
        return cls(enabled=enabled, truecolor=truecolor)

    def _fg(self, spec: ColorSpec) -> str:
        r, g, b = spec.rgb
        if self.truecolor:
            return f"\x1b[38;2;{r};{g};{b}m"
        return f"\x1b[38;5;{spec.ansi256}m"

    def paint(self, text: str, *, fg: ColorSpec | None = None, bold: bool = False, dim: bool = False) -> str:
        if not self.enabled or not text:
            return text
        parts: list[str] = []
        if bold:
            parts.append("\x1b[1m")
        if dim:
            parts.append("\x1b[2m")
        if fg is not None:
            parts.append(self._fg(fg))
        if not parts:
            return text
        return "".join(parts) + text + ANSI_RESET

    def semantic(self, text: str, name: str, *, bold: bool = False, dim: bool = False) -> str:
        spec = SEMANTIC_COLOR_SPECS.get(name)
        return self.paint(text, fg=spec, bold=bold, dim=dim)

    def rarity(self, text: str, rarity: str, *, bold: bool | None = None) -> str:
        key = (rarity or "").strip().lower()
        spec = RARITY_COLOR_SPECS.get(key)
        if bold is None:
            bold = key in {"legendary", "perfect"}
        return self.paint(text, fg=spec, bold=bool(bold))

    def heading(self, text: str) -> str:
        return self.semantic(text, "heading", bold=True)

    def label(self, text: str) -> str:
        return self.semantic(text, "label")

    def value(self, text: str) -> str:
        return self.semantic(text, "value")

    def muted(self, text: str) -> str:
        return self.semantic(text, "muted", dim=True)

    def unknown(self, text: str) -> str:
        return self.semantic(text, "unknown")


_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def visible_len(text: str) -> int:
    return len(_ANSI_RE.sub("", text))


def pad_visible(text: str, width: int) -> str:
    pad = width - visible_len(text)
    return text + (" " * pad if pad > 0 else "")


def terminal_width(*, default: int = 80, min_width: int = 30, max_width: int = 200) -> int:
    env = os.environ.get("COLUMNS")
    if env:
        try:
            cols = int(env)
        except (TypeError, ValueError):
            cols = None
        else:
            return max(min_width, min(max_width, cols))
    try:
        cols = os.get_terminal_size().columns
    except OSError:
        cols = default
    return max(min_width, min(max_width, cols))
