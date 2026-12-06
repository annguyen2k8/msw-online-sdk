"""Output formatting, redaction-aware rendering, and CLI envelopes."""

from __future__ import annotations

import json
import sys
from typing import Any

from .context import json_ready
from .terminal import ITEM_NAME_COLOR_KEYS, Style, terminal_width, visible_len


def emit_success(command: str, data: Any, *, as_json: bool) -> None:
    payload = {"ok": True, "command": command, "data": json_ready(data)}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    emit_human_profile_aware(command, payload["data"])


def emit_error(
    command: str,
    message: str,
    *,
    as_json: bool,
    error_code: str = "error",
    exit_code: int = 1,
    details: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "ok": False,
        "command": command,
        "error": {
            "code": error_code,
            "message": message,
            "exit_code": exit_code,
        },
    }
    if details:
        payload["error"]["details"] = json_ready(details)
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Error: {message}", file=sys.stderr)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _format_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _render_human(value: Any, *, indent: int = 0, key: str | None = None) -> list[str]:
    prefix = "  " * indent
    label = f"{key}: " if key is not None else ""
    if isinstance(value, dict):
        lines: list[str] = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
        child_prefix = prefix if key is None else prefix + "  "
        if not value:
            lines.append(f"{child_prefix}(empty)")
            return lines
        for k, v in value.items():
            if isinstance(v, dict):
                if not v:
                    lines.append(f"{child_prefix}{k}: {{}}")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    lines.extend(_render_human(v, indent=indent + (2 if key is not None else 1)))
            elif isinstance(v, list):
                if not v:
                    lines.append(f"{child_prefix}{k}: []")
                elif all(_is_scalar(x) for x in v):
                    rendered = ", ".join(_format_scalar(json_ready(x)) for x in v)
                    lines.append(f"{child_prefix}{k}: [{rendered}]")
                else:
                    lines.append(f"{child_prefix}{k}:")
                    for i, item in enumerate(v):
                        if _is_scalar(item):
                            lines.append(f"{child_prefix}  - {_format_scalar(json_ready(item))}")
                        elif isinstance(item, dict):
                            lines.append(f"{child_prefix}  - [{i}]")
                            lines.extend(_render_human(json_ready(item), indent=indent + (3 if key is not None else 2)))
                        elif isinstance(item, list):
                            lines.append(f"{child_prefix}  - [{i}] list[{len(item)}]")
                            lines.extend(_render_human(json_ready(item), indent=indent + (3 if key is not None else 2)))
                        else:
                            lines.append(f"{child_prefix}  - {_format_scalar(json_ready(item))}")
            else:
                lines.append(f"{child_prefix}{k}: {_format_scalar(json_ready(v))}")
        return lines
    if isinstance(value, list):
        lines = []
        if key is not None:
            lines.append(f"{prefix}{key}:")
            child_prefix = prefix + "  "
        else:
            child_prefix = prefix
        if not value:
            lines.append(f"{child_prefix}[]")
            return lines
        for i, item in enumerate(value):
            if _is_scalar(item):
                lines.append(f"{child_prefix}- {_format_scalar(json_ready(item))}")
            elif isinstance(item, dict):
                lines.append(f"{child_prefix}- [{i}]")
                lines.extend(_render_human(json_ready(item), indent=len(child_prefix) // 2 + 1))
            else:
                lines.append(f"{child_prefix}- {type(item).__name__}")
        return lines
    return [f"{prefix}{label}{_format_scalar(json_ready(value))}"]


def _colorize_known_item_name(style: Style, text: str) -> str:
    # Only colorize evidence-backed item identities (name + optional " xN" suffix).
    name = text
    suffix = ""
    if " x" in text:
        maybe_name, maybe_n = text.rsplit(" x", 1)
        if maybe_n.strip() and maybe_n.strip().replace(",", "").replace(".", "").isdigit():
            name = maybe_name
            suffix = " x" + maybe_n
    key = ITEM_NAME_COLOR_KEYS.get(name)
    if key:
        return style.item(name, key) + suffix
    return text


def _styled_line(style: Style, line: str) -> str:
    # Colorize "Label: value" conservatively.
    if ": " in line:
        label, value = line.split(": ", 1)
        low = label.strip().lower()
        if "unknown" in value.lower() or value.strip() in {"(empty)", "unavailable"}:
            value_s = style.unknown(value)
        elif any(x in low for x in ("rank", "trophy", "league", "season")):
            value_s = style.semantic(value, "rank")
        else:
            # Ordinary numerical statistics use the neutral foreground.
            value_s = style.value(value)
        return f"{style.label(label + ':')} {value_s}"
    if line.startswith("[") and "]" in line:
        # Equipment line starts with rarity tag
        return _style_equipment_line(style, line)
    if "Unknown" in line:
        return style.unknown(line)
    # Resource list lines may be plain "Name xN".
    colored = _colorize_known_item_name(style, line)
    if colored != line:
        return colored
    return line


def _style_equipment_line(style: Style, line: str) -> str:
    # Examples: "Engine: [RARE] Rare Engine RE-..." or "[RARE] Rare Engine ..."
    out = line
    # colorize slot prefix
    if ": " in out and not out.startswith("["):
        slot, rest = out.split(": ", 1)
        out = style.label(slot + ":") + " " + _style_equipment_line(style, rest)
        return out
    for tag, rarity in (("[COMMON]", "common"), ("[RARE]", "rare"), ("[UNIQUE]", "unique"), ("[LEGENDARY]", "legendary"), ("[PERFECT]", "perfect")):
        if out.startswith(tag + " "):
            rest = out[len(tag) + 1 :]
            # split name/model code/details
            parts = rest.split(" (", 1)
            main = parts[0]
            detail = " (" + parts[1] if len(parts) > 1 else ""
            # model code often last token-like CODE-...
            mparts = main.rsplit(" ", 1)
            if len(mparts) == 2 and "-" in mparts[1] and len(mparts[1]) >= 4:
                name, code = mparts[0], mparts[1]
                main_s = style.rarity(name, rarity) + " " + style.muted(code)
            else:
                main_s = style.rarity(main, rarity)
            detail_s = style.muted(detail) if detail else ""
            return style.rarity(tag, rarity) + " " + main_s + detail_s
    if "Unknown" in out:
        return style.unknown(out)
    return out


def _wrap_line(line: str, *, width: int, indent: str = "  - ", cont_indent: str = "    ") -> list[str]:
    if width <= 20 or visible_len(line) <= width:
        return [line]
    # Simple width-aware wrap for plain/ANSI lines by visible length.
    raw = line
    prefix = indent if raw.startswith(indent) else ""
    body = raw[len(prefix):] if prefix else raw
    words = body.split(" ")
    if not words:
        return [raw]
    lines: list[str] = []
    cur = prefix + words[0]
    for word in words[1:]:
        candidate = cur + " " + word
        if visible_len(candidate) <= width:
            cur = candidate
        else:
            lines.append(cur)
            cur = cont_indent + word
    lines.append(cur)
    return lines


def _render_presentation(presentation: dict[str, Any], *, style: Style, width: int) -> list[str]:
    lines: list[str] = []
    title = str(presentation.get("title") or "Profile")
    subtitle = presentation.get("subtitle")
    kind = str(presentation.get("kind") or "")
    header = title
    if kind == "profile_show_detailed":
        header = f"{title} — Detailed"
    elif kind == "profile_show":
        header = f"{title} — Profile"
    lines.extend(_wrap_line(style.heading(header), width=width, indent="", cont_indent="    "))
    if subtitle:
        lines.extend(_wrap_line(style.semantic(str(subtitle), "identity"), width=width, indent="", cont_indent="    "))

    for section in presentation.get("sections") or []:
        if not isinstance(section, dict):
            continue
        stitle = str(section.get("title") or "Section")
        slines = section.get("lines") or []
        if not isinstance(slines, list) or not slines:
            continue
        lines.append("")
        lines.extend(_wrap_line(style.heading(stitle), width=width, indent="", cont_indent="    "))
        for item in slines:
            text = str(item)
            is_cont = text.startswith("    ")
            render_text = text[4:] if is_cont else text
            rendered = _styled_line(style, render_text)
            # equipment lines already styled; avoid double styling confusion
            if render_text.startswith("[") or (": [" in render_text):
                rendered = _style_equipment_line(style, render_text)
            if is_cont:
                lines.extend(_wrap_line("    " + rendered, width=width, indent="    ", cont_indent="    "))
            else:
                lines.extend(_wrap_line("  - " + rendered, width=width, indent="  - ", cont_indent="    "))
    return lines


def emit_human_profile_aware(command: str, data: Any) -> None:
    if isinstance(data, dict):
        presentation = data.get("presentation")
        if isinstance(presentation, dict):
            style = Style.from_env(stream=sys.stdout)
            width = terminal_width()
            for line in _render_presentation(presentation, style=style, width=width):
                print(line)
            return
    emit_human(data)


def emit_human(data: Any) -> None:
    if data is None:
        return
    rendered = json_ready(data)
    if isinstance(rendered, str):
        print(rendered)
        return
    if isinstance(rendered, (dict, list)):
        for line in _render_human(rendered):
            print(line)
        return
    print(_format_scalar(rendered))
