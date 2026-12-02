"""Shared path fixtures for the test suite."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_DIR = REPO_ROOT / "protocol"
DISCOVERY_DIR = REPO_ROOT / "discovery"
EVIDENCE_DIR = REPO_ROOT / "evidence"
EXAMPLES_DIR = REPO_ROOT / "examples"
SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"
