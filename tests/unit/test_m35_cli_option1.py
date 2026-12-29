"""Tests for M35 CLI Option 1 consolidation: offline info/inspect in msw-sdk and legacy deprecation."""

from __future__ import annotations

import json

import pytest

from minesweeper_sdk import __version__
from minesweeper_sdk.__main__ import main as legacy_main
from minesweeper_sdk.cli.main import EXIT_NOT_FOUND, EXIT_OK, main as cli_main


def _run_msw_sdk(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = cli_main(args)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_msw_sdk_info_json_and_human(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run_msw_sdk(["info", "--json"], capsys)
    assert code == EXIT_OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "info"
    data = payload["data"]
    assert data["total_controllers"] == 254
    assert data["sdk_version"] == __version__
    assert "python_version" in data

    code_h, out_h, err_h = _run_msw_sdk(["info"], capsys)
    assert code_h == EXIT_OK
    assert err_h == ""
    assert "total_controllers: 254" in out_h
    assert f"sdk_version: {__version__}" in out_h


def test_msw_sdk_inspect_summary_and_human(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run_msw_sdk(["inspect", "--json"], capsys)
    assert code == EXIT_OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "inspect"
    assert payload["data"]["total_controllers"] == 254

    code_h, out_h, err_h = _run_msw_sdk(["inspect"], capsys)
    assert code_h == EXIT_OK
    assert err_h == ""
    assert "total_controllers: 254" in out_h


def test_msw_sdk_inspect_controller_found_and_not_found(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run_msw_sdk(["inspect", "--controller", "GetMarketPriceWS", "--json"], capsys)
    assert code == EXIT_OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "inspect"
    assert payload["data"]["controller"] == "GetMarketPriceWS"

    code_nf, out_nf, _err_nf = _run_msw_sdk(["inspect", "--controller", "NonExistentWS", "--json"], capsys)
    assert code_nf == EXIT_NOT_FOUND
    payload_nf = json.loads(out_nf)
    assert payload_nf["ok"] is False
    assert payload_nf["error"]["code"] == "not_found"


def test_msw_sdk_inspect_controllers_events_and_frames(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run_msw_sdk(["inspect", "--list-controllers", "--role", "hint", "--json"], capsys)
    assert code == EXIT_OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "inspect"
    assert payload["data"]["count"] == len(payload["data"]["controllers"])
    assert payload["data"]["count"] > 0
    assert all(c["role"] == "hint" for c in payload["data"]["controllers"])

    code_s, out_s, err_s = _run_msw_sdk(["inspect", "--search", "GetGuesses", "--json"], capsys)
    assert code_s == EXIT_OK
    assert err_s == ""
    payload_s = json.loads(out_s)
    assert payload_s["ok"] is True
    assert payload_s["data"]["count"] >= 1
    assert any("GetGuesses" in c["controller"] for c in payload_s["data"]["controllers"])

    code_e, out_e, err_e = _run_msw_sdk(["inspect", "--list-events", "--json"], capsys)
    assert code_e == EXIT_OK
    assert err_e == ""
    payload_e = json.loads(out_e)
    assert payload_e["ok"] is True
    for key in ("typed_events", "protocol_events", "synthetic_events"):
        assert key in payload_e["data"]
        assert isinstance(payload_e["data"][key], list)

    code_f, out_f, err_f = _run_msw_sdk(["inspect", "--frames", "--json"], capsys)
    assert code_f == EXIT_OK
    assert err_f == ""
    payload_f = json.loads(out_f)
    assert payload_f["ok"] is True
    assert "total_frames" in payload_f["data"]


def test_legacy_cli_emits_stderr_deprecation_and_preserves_stdout_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code_info = legacy_main(["info", "--json"])
    cap_info = capsys.readouterr()
    assert code_info == 0
    info_payload = json.loads(cap_info.out)
    assert info_payload["total_controllers"] == 254
    assert info_payload["sdk_version"] == __version__
    assert "deprecated" in cap_info.err.lower()
    assert "msw-sdk" in cap_info.err

    code_insp = legacy_main(["inspect"])
    cap_insp = capsys.readouterr()
    assert code_insp == 0
    insp_payload = json.loads(cap_insp.out)
    assert insp_payload["total_controllers"] == 254
    assert "deprecated" in cap_insp.err.lower()
    assert "msw-sdk" in cap_insp.err
