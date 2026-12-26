"""Terminal styling helpers for msw-sdk CLI.

Centralized ANSI color support with NO_COLOR / non-TTY safety.
No external dependencies.

Color evidence (build 1064, local assets):
- Equipment rarity text colors: assets/styles-1064.css (.equipment-rarity-0..6).
- Equipment rarity border/background accents: assets/styles-1064.css (.equipment-item-rarity-0..6).
- Gem icon dominant fills: https://minesweeper.online/img/gems/{id}.svg (same IDs used by assets/index-1064.js).
- Minecoin/vip coin/arena coin/parts icon fills: /img/item/coin.svg, /img/item/vip-coin-crown.svg,
  /img/arena-coins/{id}.svg, /img/item/parts{id}.svg (paths referenced by assets/index-1064.js).

Source colors are preserved as evidence; terminal colors may be adapted for dark-background readability.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from typing import Any

ANSI_RESET = "\x1b[0m"


@dataclass(frozen=True)
class ColorEvidence:
    """A source-backed color mapping."""

    key: str
    name: str
    source_hex: str
    terminal_hex: str
    ansi256: int
    role: str
    source: str
    confidence: str  # verified_source | asset_derived | adapted | unresolved
    notes: str = ""


def _xterm256_palette() -> dict[int, tuple[int, int, int]]:
    pal: dict[int, tuple[int, int, int]] = {}
    basic = [
        (0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0),
        (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229),
        (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0),
        (92, 92, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
    ]
    for i, rgb in enumerate(basic):
        pal[i] = rgb
    levels = [0, 95, 135, 175, 215, 255]
    for r in range(6):
        for g in range(6):
            for b in range(6):
                idx = 16 + 36 * r + 6 * g + b
                pal[idx] = (levels[r], levels[g], levels[b])
    for i in range(24):
        v = 8 + i * 10
        pal[232 + i] = (v, v, v)
    return pal


_XTERM256 = _xterm256_palette()


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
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
    source_hex: str = ""

    @classmethod
    def from_hex(cls, name: str, hex_color: str, *, source_hex: str = "") -> ColorSpec:
        return cls(name=name, hex=hex_color.upper(), ansi256=nearest_ansi256(hex_color), source_hex=(source_hex or hex_color).upper())

    @property
    def rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.hex)


# ---------------------------------------------------------------------------
# Equipment rarity (verified source: assets/styles-1064.css)
# CSS text colors are source-of-truth; terminal colors are adapted for dark BG.
# ---------------------------------------------------------------------------
EQUIPMENT_RARITY_EVIDENCE: dict[str, ColorEvidence] = {
    "common": ColorEvidence(
        key="common", name="Common", source_hex="#3C763D", terminal_hex="#5FD75F", ansi256=nearest_ansi256("#5FD75F"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-0 color",
        confidence="verified_source_adapted", notes="Source is web text color; terminal adapted for dark-background readability."),
    "rare": ColorEvidence(
        key="rare", name="Rare", source_hex="#236A97", terminal_hex="#5FAFD7", ansi256=nearest_ansi256("#5FAFD7"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-1 color",
        confidence="verified_source_adapted", notes="Source is web text color; terminal adapted for dark-background readability."),
    "unique": ColorEvidence(
        key="unique", name="Unique", source_hex="#A040C0", terminal_hex="#D787FF", ansi256=nearest_ansi256("#D787FF"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-2 color",
        confidence="verified_source_adapted", notes="Source is web text color; terminal adapted for dark-background readability."),
    "legendary": ColorEvidence(
        key="legendary", name="Legendary", source_hex="#D05000", terminal_hex="#FFAF00", ansi256=nearest_ansi256("#FFAF00"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-3 color",
        confidence="verified_source_adapted", notes="Source is web text color; terminal adapted for dark-background readability."),
    "perfect": ColorEvidence(
        key="perfect", name="Perfect", source_hex="#A94442", terminal_hex="#FF5F5F", ansi256=nearest_ansi256("#FF5F5F"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-4,.equipment-rarity-5 color",
        confidence="verified_source_adapted", notes="Source is web text color (rarity 4/5 share #A94442); terminal adapted for dark-background readability."),
    "ascended": ColorEvidence(
        key="ascended", name="Ascended", source_hex="#CC5555", terminal_hex="#FF8787", ansi256=nearest_ansi256("#FF8787"),
        role="equipment_rarity_text", source="assets/styles-1064.css:.equipment-rarity-6 color + assets/en-1064.js equipment_rarity_6=Ascended",
        confidence="verified_source_adapted", notes="Rarity 6 exists in assets/catalog/CSS; not part of 5 model-code prefixes. Terminal adapted."),
}

RARITY_BY_PREFIX: dict[str, str] = {
    "C": "common",
    "R": "rare",
    "U": "unique",
    "L": "legendary",
    "P": "perfect",
}
RARITY_LABELS: dict[str, str] = {k: v.name for k, v in EQUIPMENT_RARITY_EVIDENCE.items()}
EQUIPMENT_TYPE_BY_PREFIX: dict[str, str] = {
    "E": "Engine",
    "H": "Hull",
    "T": "Torpedoes",
    "R": "Radar",
    "S": "Sonar",
}

# ---------------------------------------------------------------------------
# Item/resource identity colors (asset-derived). Used only when identity is known.
# These are NOT rarity colors and must not be reused as generic semantic colors.
# ---------------------------------------------------------------------------
ITEM_COLOR_EVIDENCE: dict[str, ColorEvidence] = {
    # Currency
    "minecoin": ColorEvidence("minecoin", "Minecoin", "#FFD578", "#FFD578", nearest_ansi256("#FFD578"), "currency_icon_fill", "/img/item/coin.svg fill (assets/index-1064.js)", "asset_derived"),
    "vip_coin": ColorEvidence("vip_coin", "VIP coin", "#F5CB68", "#F5CB68", nearest_ansi256("#F5CB68"), "currency_icon_fill", "/img/item/vip-coin-crown.svg fill (assets/index-1064.js)", "asset_derived"),
    # Gems (catalog IDs 1..10 map to /img/gems/{id}.svg)
    "gem_topaz": ColorEvidence("gem_topaz", "Topaz", "#FF8844", "#FFAF5F", nearest_ansi256("#FFAF5F"), "gem_icon_fill", "/img/gems/1.svg dominant fill (.cls-2)", "asset_derived_adapted", "Source extracted from SVG; terminal adapted for readability."),
    "gem_ruby": ColorEvidence("gem_ruby", "Ruby", "#FF6677", "#FF5F87", nearest_ansi256("#FF5F87"), "gem_icon_fill", "/img/gems/2.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_sapphire": ColorEvidence("gem_sapphire", "Sapphire", "#33BBFF", "#5FD7FF", nearest_ansi256("#5FD7FF"), "gem_icon_fill", "/img/gems/3.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_amethyst": ColorEvidence("gem_amethyst", "Amethyst", "#EA75DB", "#D787D7", nearest_ansi256("#D787D7"), "gem_icon_fill", "/img/gems/4.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_onyx": ColorEvidence("gem_onyx", "Onyx", "#999999", "#B2B2B2", nearest_ansi256("#B2B2B2"), "gem_icon_fill", "/img/gems/5.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG; low-contrast stone."),
    "gem_aquamarine": ColorEvidence("gem_aquamarine", "Aquamarine", "#4ACFFF", "#87D7FF", nearest_ansi256("#87D7FF"), "gem_icon_fill", "/img/gems/6.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_emerald": ColorEvidence("gem_emerald", "Emerald", "#21B513", "#5FD75F", nearest_ansi256("#5FD75F"), "gem_icon_fill", "/img/gems/7.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_garnet": ColorEvidence("gem_garnet", "Garnet", "#FF6666", "#FF5F5F", nearest_ansi256("#FF5F5F"), "gem_icon_fill", "/img/gems/8.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_jade": ColorEvidence("gem_jade", "Jade", "#89DB9A", "#87D7AF", nearest_ansi256("#87D7AF"), "gem_icon_fill", "/img/gems/9.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    "gem_diamond": ColorEvidence("gem_diamond", "Diamond", "#E7E7E7", "#E4E4E4", nearest_ansi256("#E4E4E4"), "gem_icon_fill", "/img/gems/10.svg dominant fill", "asset_derived_adapted", "Source extracted from SVG."),
    # Arena coins (catalog IDs 40..50 map to /img/arena-coins/{id}.svg)
    "arena_coin_old": ColorEvidence("arena_coin_old", "Old arena coins", "#EEEEEE", "#EEEEEE", nearest_ansi256("#EEEEEE"), "arena_coin_icon_fill", "/img/arena-coins/40.svg fill", "asset_derived"),
    "arena_coin_gold": ColorEvidence("arena_coin_gold", "Gold arena coins", "#FFAA44", "#FFAF5F", nearest_ansi256("#FFAF5F"), "arena_coin_icon_fill", "/img/arena-coins/41.svg fill", "asset_derived"),
    "arena_coin_copper": ColorEvidence("arena_coin_copper", "Copper arena coins", "#FF9977", "#FFAF87", nearest_ansi256("#FFAF87"), "arena_coin_icon_fill", "/img/arena-coins/42.svg fill", "asset_derived"),
    "arena_coin_silver": ColorEvidence("arena_coin_silver", "Silver arena coins", "#AACCFF", "#AFD7FF", nearest_ansi256("#AFD7FF"), "arena_coin_icon_fill", "/img/arena-coins/43.svg fill", "asset_derived"),
    "arena_coin_nickel": ColorEvidence("arena_coin_nickel", "Nickel arena coins", "#CCAAEE", "#D7AFFF", nearest_ansi256("#D7AFFF"), "arena_coin_icon_fill", "/img/arena-coins/44.svg fill", "asset_derived"),
    "arena_coin_steel": ColorEvidence("arena_coin_steel", "Steel arena coins", "#AAAAAA", "#A8A8A8", nearest_ansi256("#A8A8A8"), "arena_coin_icon_fill", "/img/arena-coins/45.svg fill", "asset_derived"),
    "arena_coin_iron": ColorEvidence("arena_coin_iron", "Iron arena coins", "#77CCCC", "#87D7D7", nearest_ansi256("#87D7D7"), "arena_coin_icon_fill", "/img/arena-coins/46.svg fill", "asset_derived"),
    "arena_coin_palladium": ColorEvidence("arena_coin_palladium", "Palladium arena coins", "#88DDAA", "#87D7AF", nearest_ansi256("#87D7AF"), "arena_coin_icon_fill", "/img/arena-coins/47.svg fill", "asset_derived"),
    "arena_coin_titanium": ColorEvidence("arena_coin_titanium", "Titanium arena coins", "#DDAABB", "#D7AFB7", nearest_ansi256("#D7AFB7"), "arena_coin_icon_fill", "/img/arena-coins/48.svg fill", "asset_derived"),
    "arena_coin_zinc": ColorEvidence("arena_coin_zinc", "Zinc arena coins", "#BBCC99", "#AFD787", nearest_ansi256("#AFD787"), "arena_coin_icon_fill", "/img/arena-coins/49.svg fill", "asset_derived"),
    "arena_coin_platinum": ColorEvidence("arena_coin_platinum", "Platinum arena coins", "#D3D3D3", "#D0D0D0", nearest_ansi256("#D0D0D0"), "arena_coin_icon_fill", "/img/arena-coins/50.svg fill", "asset_derived"),
    # Equipment parts (catalog IDs 17..29 map to /img/item/parts{id}.svg; fill color matches rarity/gem identity)
    "parts_rare": ColorEvidence("parts_rare", "Rare parts", "#60A0F7", "#5FAFFF", nearest_ansi256("#5FAFFF"), "parts_icon_fill", "/img/item/parts17.svg fill", "asset_derived"),
    "parts_unique": ColorEvidence("parts_unique", "Unique parts", "#C080F0", "#D787FF", nearest_ansi256("#D787FF"), "parts_icon_fill", "/img/item/parts18.svg fill", "asset_derived"),
    "parts_legendary": ColorEvidence("parts_legendary", "Legendary parts", "#F09000", "#FFAF00", nearest_ansi256("#FFAF00"), "parts_icon_fill", "/img/item/parts19.svg fill", "asset_derived"),
}

# Map known catalog IDs to item color keys (evidence-backed by JS image paths + catalog IDs).
GEM_ID_COLOR_KEYS: dict[str, str] = {
    "1": "gem_topaz", "2": "gem_ruby", "3": "gem_sapphire", "4": "gem_amethyst", "5": "gem_onyx",
    "6": "gem_aquamarine", "7": "gem_emerald", "8": "gem_garnet", "9": "gem_jade", "10": "gem_diamond",
}
ARENA_COIN_ID_COLOR_KEYS: dict[str, str] = {
    "40": "arena_coin_old", "41": "arena_coin_gold", "42": "arena_coin_copper", "43": "arena_coin_silver",
    "44": "arena_coin_nickel", "45": "arena_coin_steel", "46": "arena_coin_iron", "47": "arena_coin_palladium",
    "48": "arena_coin_titanium", "49": "arena_coin_zinc", "50": "arena_coin_platinum",
}
PARTS_ID_COLOR_KEYS: dict[str, str] = {
    "17": "parts_rare", "18": "parts_unique", "19": "parts_legendary",
    # 20..29 are perfect gem parts; use gem identity colors where the icon fill clearly matches the gem identity.
    "20": "gem_topaz", "21": "gem_ruby", "22": "gem_sapphire", "23": "gem_amethyst", "24": "gem_onyx",
    "25": "gem_aquamarine", "26": "gem_emerald", "27": "gem_garnet", "28": "gem_jade", "29": "gem_diamond",
}


# Arena ticket level text colors (source: assets/styles-1064.css .ticketN rules).
# These are text/UI colors, not inventory icon fills. Not all are wired to item IDs.
TICKET_LEVEL_COLOR_EVIDENCE: dict[str, ColorEvidence] = {
    "ticket_0": ColorEvidence("ticket_0", "Ticket level 0", "#666666", "#666666", nearest_ansi256("#666666"), "ticket_text_color", "assets/styles-1064.css:.ticket0 color", "verified_source"),
    "ticket_1": ColorEvidence("ticket_1", "Ticket level 1", "#CC2233", "#CC2233", nearest_ansi256("#CC2233"), "ticket_text_color", "assets/styles-1064.css:.ticket1 color", "verified_source"),
    "ticket_2": ColorEvidence("ticket_2", "Ticket level 2", "#109090", "#109090", nearest_ansi256("#109090"), "ticket_text_color", "assets/styles-1064.css:.ticket2 color", "verified_source"),
    "ticket_3": ColorEvidence("ticket_3", "Ticket level 3", "#236A97", "#236A97", nearest_ansi256("#236A97"), "ticket_text_color", "assets/styles-1064.css:.ticket3 color", "verified_source"),
    "ticket_4": ColorEvidence("ticket_4", "Ticket level 4", "#CC6600", "#CC6600", nearest_ansi256("#CC6600"), "ticket_text_color", "assets/styles-1064.css:.ticket4 color", "verified_source"),
    "ticket_5": ColorEvidence("ticket_5", "Ticket level 5", "#000000", "#A8A8A8", nearest_ansi256("#A8A8A8"), "ticket_text_color", "assets/styles-1064.css:.ticket5 color", "verified_source_adapted", "Source is black on web; adapted for dark terminal readability."),
    "ticket_6": ColorEvidence("ticket_6", "Ticket level 6", "#777777", "#777777", nearest_ansi256("#777777"), "ticket_text_color", "assets/styles-1064.css:.ticket6 color", "verified_source"),
    "ticket_7": ColorEvidence("ticket_7", "Ticket level 7", "#A040C0", "#A040C0", nearest_ansi256("#A040C0"), "ticket_text_color", "assets/styles-1064.css:.ticket7 color", "verified_source"),
    "ticket_8": ColorEvidence("ticket_8", "Ticket level 8", "#3C763D", "#3C763D", nearest_ansi256("#3C763D"), "ticket_text_color", "assets/styles-1064.css:.ticket8 color", "verified_source"),
    "ticket_9": ColorEvidence("ticket_9", "Ticket level 9", "#808000", "#808000", nearest_ansi256("#808000"), "ticket_text_color", "assets/styles-1064.css:.ticket9 color", "verified_source"),
}

# Semantic UI colors (terminal-only; not claimed as game-source identity colors).
SEMANTIC_COLORS: dict[str, str] = {
    "identity": "#7DD3FC",
    "rank": "#F59E0B",
    "achievement": "#34D399",
    "performance": "#A5B4FC",
    "league": "#F97316",
    "value": "#E5E7EB",
    "label": "#9CA3AF",
    "unknown": "#9CA3AF",
    "positive": "#86EFAC",
    "negative": "#FCA5A5",
    "neutral": "#D1D5DB",
    "resource": "#93C5FD",
    "heading": "#F3F4F6",
    "muted": "#6B7280",
}


def _build_color_map(values: dict[str, str]) -> dict[str, ColorSpec]:
    return {k: ColorSpec.from_hex(k, v) for k, v in values.items()}


RARITY_COLOR_SPECS = {k: ColorSpec.from_hex(k, v.terminal_hex, source_hex=v.source_hex) for k, v in EQUIPMENT_RARITY_EVIDENCE.items()}
ITEM_COLOR_SPECS = {k: ColorSpec.from_hex(k, v.terminal_hex, source_hex=v.source_hex) for k, v in ITEM_COLOR_EVIDENCE.items()}
SEMANTIC_COLOR_SPECS = _build_color_map(SEMANTIC_COLORS)

# Backward-compat name used by existing tests/imports.
EQUIPMENT_RARITY_COLORS: dict[str, str] = {k: v.terminal_hex.upper() for k, v in EQUIPMENT_RARITY_EVIDENCE.items()}

# Known item display names (catalog-resolved) -> color key. Only evidence-backed identities.
ITEM_NAME_COLOR_KEYS: dict[str, str] = {
    "Minecoins": "minecoin",
    "Minecoin": "minecoin",
    "VIP coins": "vip_coin",
    "Topaz": "gem_topaz",
    "Ruby": "gem_ruby",
    "Sapphire": "gem_sapphire",
    "Amethyst": "gem_amethyst",
    "Onyx": "gem_onyx",
    "Aquamarine": "gem_aquamarine",
    "Emerald": "gem_emerald",
    "Garnet": "gem_garnet",
    "Jade": "gem_jade",
    "Diamond": "gem_diamond",
    "Old arena coins": "arena_coin_old",
    "Gold arena coins": "arena_coin_gold",
    "Copper arena coins": "arena_coin_copper",
    "Silver arena coins": "arena_coin_silver",
    "Nickel arena coins": "arena_coin_nickel",
    "Steel arena coins": "arena_coin_steel",
    "Iron arena coins": "arena_coin_iron",
    "Palladium arena coins": "arena_coin_palladium",
    "Titanium arena coins": "arena_coin_titanium",
    "Zinc arena coins": "arena_coin_zinc",
    "Platinum arena coins": "arena_coin_platinum",
    "Rare parts": "parts_rare",
    "Unique parts": "parts_unique",
    "Legendary parts": "parts_legendary",
    "Perfect topaz parts": "gem_topaz",
    "Perfect ruby parts": "gem_ruby",
    "Perfect sapphire parts": "gem_sapphire",
    "Perfect amethyst parts": "gem_amethyst",
    "Perfect onyx parts": "gem_onyx",
    "Perfect aquamarine parts": "gem_aquamarine",
    "Perfect emerald parts": "gem_emerald",
    "Perfect garnet parts": "gem_garnet",
    "Perfect jade parts": "gem_jade",
    "Perfect diamond parts": "gem_diamond",
}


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
            bold = key in {"legendary", "perfect", "ascended"}
        return self.paint(text, fg=spec, bold=bool(bold))

    def item(self, text: str, item_key: str, *, bold: bool = False) -> str:
        spec = ITEM_COLOR_SPECS.get(item_key)
        return self.paint(text, fg=spec, bold=bold)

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
            env_cols = int(env)
        except (TypeError, ValueError):
            pass
        else:
            return max(min_width, min(max_width, env_cols))
    try:
        cols = os.get_terminal_size().columns
    except OSError:
        cols = default
    return max(min_width, min(max_width, cols))


def color_inventory() -> list[dict[str, Any]]:
    """Structured source-backed color inventory for docs/tests."""
    rows: list[dict[str, Any]] = []
    for ev in EQUIPMENT_RARITY_EVIDENCE.values():
        rows.append({
            "category": "equipment_rarity",
            "name": ev.name,
            "key": ev.key,
            "source_hex": ev.source_hex,
            "terminal_hex": ev.terminal_hex,
            "ansi256": ev.ansi256,
            "role": ev.role,
            "source": ev.source,
            "confidence": ev.confidence,
            "notes": ev.notes,
        })
    for ev in ITEM_COLOR_EVIDENCE.values():
        rows.append({
            "category": "item_identity",
            "name": ev.name,
            "key": ev.key,
            "source_hex": ev.source_hex,
            "terminal_hex": ev.terminal_hex,
            "ansi256": ev.ansi256,
            "role": ev.role,
            "source": ev.source,
            "confidence": ev.confidence,
            "notes": ev.notes,
        })
    for ev in TICKET_LEVEL_COLOR_EVIDENCE.values():
        rows.append({
            "category": "arena_ticket_level",
            "name": ev.name,
            "key": ev.key,
            "source_hex": ev.source_hex,
            "terminal_hex": ev.terminal_hex,
            "ansi256": ev.ansi256,
            "role": ev.role,
            "source": ev.source,
            "confidence": ev.confidence,
            "notes": ev.notes,
        })
    return rows
