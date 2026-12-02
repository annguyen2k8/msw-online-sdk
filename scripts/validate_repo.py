#!/usr/bin/env python3
"""Validate all generated JSON, Markdown deliverables, links, and absence of sensitive tokens."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_MD = [
    "README.md",
    "CHANGELOG.md",
    "docs/README.md",
    "docs/QUICKSTART.md",
    "docs/API_REFERENCE.md",
    "docs/AUTHENTICATION_GUIDE.md",
    "docs/PROTOCOL_COMPATIBILITY.md",
    "docs/SECURITY.md",
    "docs/reports/EXECUTIVE_SUMMARY.md",
    "docs/reports/ARCHITECTURE.md",
    "docs/reports/API_CATALOG.md",
    "docs/reports/WEBSOCKET_PROTOCOL.md",
    "docs/reports/ROUTE_MAP.md",
    "docs/reports/AUTHENTICATION.md",
    "docs/reports/DATA_SCHEMAS.md",
    "docs/reports/SECURITY_OBSERVATIONS.md",
    "docs/reports/DISCOVERY_METHODOLOGY.md",
    "docs/reports/FINDINGS_AND_LIMITATIONS.md",
    "docs/reports/COMPATIBILITY_MATRIX.md",
    "docs/reports/HARDENING_AUDIT.md",
    "docs/reports/SECURITY_REVIEW.md",
    "docs/reports/TEST_COVERAGE.md",
    "discovery/FEATURE_MAP.md",
    "discovery/COVERAGE_MATRIX.md",
    "evidence/README.md",
    "evidence/STATIC_VERIFIED/README.md",
    "evidence/MOCK_VERIFIED/README.md",
    "evidence/LIVE_VERIFIED/README.md",
    "examples/README.md",
]

REQUIRED_JSON = [
    "discovery/inventory.json",
    "discovery/FEATURE_MAP.json",
    "protocol/http-api/endpoints.json",
    "protocol/websocket/controllers.json",
    "protocol/websocket/events.json",
    "protocol/websocket/topology.json",
    "protocol/routers/routes.json",
    "protocol/schemas/schemas.json",
]

SENSITIVE_PATTERNS = [
    re.compile(r"connect\.sid=s%3A[A-Za-z0-9._-]+"),
    re.compile(r'"ticket"\s*:\s*"(?!<REDACTED)[^"]{10,}"'),
    re.compile(r'"session"\s*:\s*"(?!<REDACTED)[^"]{10,}"'),
    re.compile(r'"sessionId"\s*:\s*"(?!<REDACTED)[^"]{10,}"'),
]


def main() -> None:
    errors = []

    for rel in REQUIRED_MD:
        p = ROOT / rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty Markdown deliverable: {rel}")
            continue
        text = p.read_text(encoding="utf-8")
        # Strip fenced code blocks and single-line inline code spans before checking markdown links
        text_no_code = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        text_no_code = re.sub(r"`[^`\n]+`", "", text_no_code)
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text_no_code):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            target_path = (p.parent / target.split("#")[0]).resolve()
            if not target_path.exists():
                errors.append(f"Broken link in {rel}: {target}")

    for rel in REQUIRED_JSON:
        p = ROOT / rel
        if not p.exists():
            errors.append(f"Missing JSON deliverable: {rel}")
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {rel}: {exc}")

    # Scan evidence/, docs, and JSON for unredacted secrets
    skip_dirs = {".git", ".venv", "venv", "build", "dist", "assets", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        if p.suffix in (".md", ".json", ".txt", ".html", ".xml", ".js"):
            content = p.read_text(encoding="utf-8", errors="replace")
            for pat in SENSITIVE_PATTERNS:
                if pat.search(content):
                    errors.append(f"Potential unredacted secret in {p.relative_to(ROOT)} matching {pat.pattern}")

    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(" -", e)
        raise SystemExit(1)

    print(
        f"VALIDATION PASSED: All {len(REQUIRED_MD)} Markdown files, {len(REQUIRED_JSON)} JSON files, "
        "relative links, and secret-redaction checks succeeded."
    )


if __name__ == "__main__":
    main()
