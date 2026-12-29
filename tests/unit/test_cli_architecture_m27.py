from __future__ import annotations

import importlib
import subprocess
import sys

from minesweeper_sdk.cli.errors import (
    EXIT_AUTH,
    EXIT_INTERRUPTED,
    EXIT_NETWORK,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_USAGE,
    CLIError,
)
from minesweeper_sdk.cli.parser import build_parser


def test_cli_main_module_exports_are_compatible() -> None:
    mod = importlib.import_module("minesweeper_sdk.cli.main")
    assert callable(mod.main)
    assert callable(mod.build_parser)
    assert mod.DEFAULT_SESSION_FILE.name == "session.json"
    assert mod.EXIT_OK == EXIT_OK
    assert mod.EXIT_USAGE == EXIT_USAGE
    assert mod.EXIT_AUTH == EXIT_AUTH
    assert mod.EXIT_NETWORK == EXIT_NETWORK
    assert mod.EXIT_NOT_FOUND == EXIT_NOT_FOUND
    assert mod.EXIT_INTERRUPTED == EXIT_INTERRUPTED
    assert mod.CLIError is CLIError


def test_parser_and_entrypoint_smoke() -> None:
    parser = build_parser()
    args = parser.parse_args(["profile", "inventory", "--user-id", "7"])
    assert args.command == "profile"
    assert args.profile_cmd == "inventory"
    assert args.user_id == 7
    # package entrypoint delegates to cli.main.main
    from minesweeper_sdk.cli import main as cli_entry

    assert cli_entry([]) == EXIT_OK


def test_cli_module_imports_have_no_circular_import_error() -> None:
    # Re-import key modules to catch circular-import regressions.
    for name in [
        "minesweeper_sdk.cli.context",
        "minesweeper_sdk.cli.output",
        "minesweeper_sdk.cli.parser",
        "minesweeper_sdk.cli.errors",
        "minesweeper_sdk.cli.commands.auth",
        "minesweeper_sdk.cli.commands.session",
        "minesweeper_sdk.cli.commands.profile",
        "minesweeper_sdk.cli.commands.protocol",
        "minesweeper_sdk.cli.main",
    ]:
        sys.modules.pop(name, None)
        importlib.import_module(name)


def test_cli_module_entrypoint_smoke() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "minesweeper_sdk.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "msw-sdk" in proc.stdout
