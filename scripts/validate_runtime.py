#!/usr/bin/env python3
"""Validate runtime/ deliverables, JSON schemas, markdown links, and redaction."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_RUNTIME_MD = [
    "docs/reports/RUNTIME_VERIFICATION.md",
    "docs/reports/ENVIRONMENT_AUDIT.md",
    "docs/reports/CAPTURE_METHODOLOGY.md",
    "docs/reports/CONNECTION_LIFECYCLE.md",
    "docs/reports/PROTOCOL_COMPARISON.md",
    "docs/reports/COVERAGE_REPORT.md",
]

REQUIRED_RUNTIME_JSON = [
    "protocol/runtime/environment_audit.json",
    "protocol/runtime/FRAME_INVENTORY.json",
    "protocol/runtime/RPC_VERIFICATION.json",
    "protocol/runtime/EVENT_VERIFICATION.json",
    "evidence/LIVE_VERIFIED/raw_capture_redacted.json",
    "evidence/LIVE_VERIFIED/selective_verification_redacted.json",
]

SENSITIVE_PATTERNS = [
    re.compile(r"connect\.sid=s%3A[A-Za-z0-9._-]+"),
    re.compile(r'"ticket"\s*:\s*"(?!<REDACTED)[^"]{10,}"'),
    re.compile(r'"session"\s*:\s*"(?!<REDACTED)[^"]{10,}"'),
    re.compile(r'"sessionId"\s*:\s*"(?!<REDACTED)\d+"'),
    re.compile(r'"userId"\s*:\s*(?!null|<REDACTED)\d+'),
]


def main() -> None:
    errors = []

    for rel in REQUIRED_RUNTIME_MD:
        p = ROOT / rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty Markdown: {rel}")
            continue
        raw_text = re.sub(r"```.*?```", "", p.read_text(encoding="utf-8"), flags=re.DOTALL)
        text = re.sub(r"`[^`\n]+`", "", raw_text)
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            if not (p.parent / target.split("#")[0]).resolve().exists():
                errors.append(f"Broken link in {rel}: {target}")

    for rel in REQUIRED_RUNTIME_JSON:
        p = ROOT / rel
        if not p.exists():
            errors.append(f"Missing JSON: {rel}")
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {rel}: {exc}")

    # Verify static baseline files remain intact
    for rel in [
        "protocol/websocket/controllers.json",
        "protocol/websocket/events.json",
        "protocol/schemas/schemas.json",
        "discovery/inventory.json",
    ]:
        if not (ROOT / rel).exists():
            errors.append(f"Static baseline missing: {rel}")

    # Check redaction across protocol/runtime/ and live WS capture files
    runtime_files = [
        *(ROOT / "protocol" / "runtime").rglob("*"),
        ROOT / "evidence" / "LIVE_VERIFIED" / "raw_capture_redacted.json",
        ROOT / "evidence" / "LIVE_VERIFIED" / "selective_verification_redacted.json",
    ]
    ro_capture = ROOT / "evidence" / "LIVE_VERIFIED" / "readonly_verification_redacted.json"
    if ro_capture.exists():
        runtime_files.append(ro_capture)
    for p in runtime_files:
        if p.is_file() and p.suffix in (".json", ".md", ".txt"):
            content = p.read_text(encoding="utf-8", errors="replace")
            for pat in SENSITIVE_PATTERNS:
                if pat.search(content):
                    errors.append(f"Unredacted sensitive match in {p.relative_to(ROOT)}: {pat.pattern}")

    if errors:
        print("RUNTIME VALIDATION FAILED:")
        for e in errors:
            print(" -", e)
        raise SystemExit(1)

    print("RUNTIME VALIDATION PASSED: All runtime Markdown, JSON, static baseline, and redaction checks succeeded.")


if __name__ == "__main__":
    main()
