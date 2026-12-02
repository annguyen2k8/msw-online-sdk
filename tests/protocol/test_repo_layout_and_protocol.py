"""Repository layout, src/ packaging, protocol catalog sync, and link integrity tests."""

import json
from pathlib import Path
import re

import minesweeper_sdk
from tests.fixtures.paths import DISCOVERY_DIR, EVIDENCE_DIR, PROTOCOL_DIR, REPO_ROOT, SRC_DIR


def test_package_resolves_from_src_layout() -> None:
    pkg_path = Path(minesweeper_sdk.__file__).resolve()
    expected_root = (SRC_DIR / "minesweeper_sdk").resolve()
    assert pkg_path.parent == expected_root
    assert not (REPO_ROOT / "minesweeper_sdk").exists()


def test_protocol_and_bundled_catalog_in_sync() -> None:
    bundled = SRC_DIR / "minesweeper_sdk" / "_protocol_data" / "protocol"
    assert (PROTOCOL_DIR / "controllers").is_dir()
    assert (bundled / "controllers").is_dir()

    proto_ctrls = sorted(p.name for p in (PROTOCOL_DIR / "controllers").glob("*.json"))
    bundled_ctrls = sorted(p.name for p in (bundled / "controllers").glob("*.json"))
    assert len(proto_ctrls) == 250
    assert proto_ctrls == bundled_ctrls

    for fname in ("EVENT_CATALOG.json", "REQUEST_SCHEMAS.json", "RESPONSE_SCHEMAS.json"):
        assert (PROTOCOL_DIR / fname).read_text(encoding="utf-8") == (bundled / fname).read_text(encoding="utf-8")


def test_evidence_tiers_and_discovery_inventory_intact() -> None:
    for tier in ("STATIC_VERIFIED", "MOCK_VERIFIED", "LIVE_VERIFIED"):
        assert (EVIDENCE_DIR / tier).is_dir()
        assert (EVIDENCE_DIR / tier / "README.md").is_file()

    inv = json.loads((DISCOVERY_DIR / "inventory.json").read_text(encoding="utf-8"))
    assert inv["summary"]["ws_rpc_controllers"] == 250
    for rel in inv["artifacts"].values():
        assert (REPO_ROOT / rel).is_file(), f"Missing artifact referenced in inventory.json: {rel}"
    for rel in inv["runtime_verification"]["artifacts"].values():
        assert (REPO_ROOT / rel).is_file(), f"Missing runtime artifact in inventory.json: {rel}"
    for rel in inv["protocol_catalog"]["artifacts"].values():
        assert (REPO_ROOT / rel).is_file(), f"Missing protocol artifact in inventory.json: {rel}"

    cov_rows = [
        line for line in (DISCOVERY_DIR / "COVERAGE_MATRIX.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| `")
    ]
    assert len(cov_rows) == 250
    assert all(len(row.replace(r"\|", "PIPE").split("|")[1:-1]) == 9 for row in cov_rows)


def test_all_markdown_relative_links_valid() -> None:
    skip_dirs = {".git", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist", ".venv", "venv"}
    broken: list[str] = []
    for md in sorted(REPO_ROOT.rglob("*.md")):
        if any(part in skip_dirs for part in md.parts):
            continue
        raw = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.DOTALL)
        no_code = re.sub(r"`[^`\n]+`", "", raw)
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", no_code):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = (md.parent / target.split("#")[0]).resolve()
            if not resolved.exists():
                broken.append(f"{md.relative_to(REPO_ROOT)} -> {target}")
    assert broken == []
