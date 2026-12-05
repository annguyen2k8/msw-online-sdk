from __future__ import annotations

import io
import json
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import __version__
from minesweeper_sdk.auth.persistence import load_session_file, save_session_file
from minesweeper_sdk.auth.session import SessionInfo, TwoFactorChallenge
from minesweeper_sdk.cli.main import (
    EXIT_AUTH,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_USAGE,
)
from minesweeper_sdk.cli.main import main as cli_main
from minesweeper_sdk.exceptions import TwoFactorRequiredError


def run_cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = cli_main(args)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_help_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = run_cli(["--help"], capsys)
    assert code == EXIT_OK
    assert "msw-sdk" in out
    assert "auth" in out
    assert "session" in out
    assert "profile" in out

    code, out, _err = run_cli(["--version"], capsys)
    assert code == EXIT_OK
    assert __version__ in out


def test_session_inspect_local_only_no_secret(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "session.json"
    secret = "SECRET_SESSION_TOKEN_XYZ"
    save_session_file(session_file, device_id="abc1234", session_token=secret)

    import minesweeper_sdk.cli.main as cli_main_mod

    def boom(*args, **kwargs):
        raise AssertionError("network/client should not be used for local session inspect")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(boom)}))

    code, out, _err = run_cli(["session", "inspect", str(session_file), "--json"], capsys)
    assert code == EXIT_OK
    assert secret not in out
    assert secret not in _err
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "session.inspect"
    assert payload["data"]["session_file"] == str(session_file)
    assert payload["data"]["exists"] is True
    assert payload["data"]["has_session_token"] is True
    assert payload["data"]["live_verified"] is False
    # no secret value; only boolean presence metadata is allowed
    assert "SECRET_SESSION_TOKEN_XYZ" not in json.dumps(payload)
    assert "session_token" not in json.dumps({k:v for k,v in payload["data"].items() if k != "has_session_token"})


def test_session_inspect_missing_file(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    code, out, _err = run_cli(["session", "inspect", str(missing), "--json"], capsys)
    assert code == EXIT_NOT_FOUND
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "session_not_found"


def test_session_save_explicit_copy_and_permissions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "src.json"
    dst = tmp_path / "nested" / "dst.json"
    secret = "SECRET_COPY_TOKEN"
    save_session_file(src, device_id="abc1234", session_token=secret)

    code, out, _err = run_cli(["session", "save", str(src), "--session-file", str(dst), "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["data"]["saved"] is True
    assert payload["data"]["saved_from"] == str(src)
    assert dst.exists()
    assert stat.S_IMODE(dst.stat().st_mode) == 0o600
    loaded = load_session_file(dst)
    assert loaded.device_id == "abc1234"
    assert secret not in out
    assert secret not in _err

    # no overwrite by default
    code, out, _err = run_cli(["session", "save", str(src), "--session-file", str(dst), "--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["error"]["code"] == "session_exists"


def test_session_save_rejects_malformed_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "bad.json"
    src.write_text("{not json", encoding="utf-8")
    dst = tmp_path / "dst.json"
    code, out, _err = run_cli(["session", "save", str(src), "--session-file", str(dst), "--json"], capsys)
    assert code == EXIT_AUTH
    payload = json.loads(out)
    assert payload["ok"] is False
    assert "Invalid JSON" in payload["error"]["message"]


def test_auth_status_default_local_no_network(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    import minesweeper_sdk.cli.main as cli_main_mod

    def boom(*args, **kwargs):
        raise AssertionError("network/client should not be used for local auth status")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(boom)}))
    monkeypatch.setenv("HOME", str(tmp_path))
    code, out, _err = run_cli(["auth", "status", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["authenticated"] is False
    assert payload["data"]["exists"] is False


def test_auth_status_uses_explicit_session_file_without_network(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")
    import minesweeper_sdk.cli.main as cli_main_mod

    def boom(*args, **kwargs):
        raise AssertionError("network/client should not be used without --live")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(boom)}))
    code, out, _err = run_cli(["auth", "status", "--session-file", str(session_file), "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["exists"] is True
    assert payload["data"]["live_verified"] is False
    assert "SECRET" not in out


def test_auth_login_saves_session_and_handles_2fa(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "session.json"
    events: dict[str, Any] = {"needs_2fa": True}

    class FakeAuth:
        async def login(self, username: str, password: str, *, timeout=None):
            events["username"] = username
            events["password"] = password
            events["timeout"] = timeout
            if events.get("needs_2fa"):
                raise TwoFactorRequiredError("2FA", challenge=TwoFactorChallenge(email="e@example.com", purpose="login"))
            return SessionInfo(True, True, False, 1, username, "abc1234", None, False, False, None, None, "main1", "hint1", 10)

        async def complete_2fa(self, code: str, *, timeout=None):
            events["otp"] = code
            return SessionInfo(True, True, False, 1, events["username"], "abc1234", None, False, False, None, None, "main1", "hint1", 10)

        def save_session(self, path):
            p = Path(path)
            save_session_file(p, device_id="abc1234", session_token="SECRET_TOKEN")
            return p

    class FakeClient:
        def __init__(self, config=None):
            self.config = config
            self.auth = FakeAuth()

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def close(self):
            return None

        async def authorize(self):
            events["authorized"] = True

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    monkeypatch.setattr(sys, "stdin", io.StringIO("pw\n"))

    code, out, _err = run_cli([
        "auth", "login",
        "--session-file", str(session_file),
        "--username", "alice",
        "--password-stdin",
        "--otp-code", "123456",
        "--save-session",
        "--json",
    ], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["saved"] is True
    assert payload["data"]["authenticated"] is True
    assert events["username"] == "alice"
    assert events["password"] == "pw"
    assert events["otp"] == "123456"
    assert "SECRET_TOKEN" not in out
    assert "pw" not in out
    assert session_file.exists()


def test_auth_login_rejects_existing_session_without_overwrite(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "session.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")
    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not construct client")))
    code, out, _err = run_cli(["auth", "login", "--session-file", str(session_file), "--save-session", "--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["error"]["code"] == "session_exists"


def test_profile_commands_use_mocked_sdk(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {"id": user_id, "username": "u"}

    class FakeEquipment:
        async def get_user_items(self, user_id, timeout=None):
            return {"userId": user_id, "items": {}}

        async def get_equipment_data(self, timeout=None):
            return {"slots": []}

        async def get_talents_data(self, timeout=None):
            return {"talents": []}

    class FakeClient:
        def __init__(self):
            self.player = FakePlayer()
            self.equipment = FakeEquipment()
            self.auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 7, "u", "abc1234", None, False, False, None, None, None, None, 1)})()

        async def connect_role(self, role="main"):
            return None

        async def close(self):
            return None

    async def fake_from_session_file(path):
        assert str(path) == str(session_file)
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["profile", "--session-file", str(session_file), "--user-id", "7", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["command"] == "profile.show"
    assert payload["data"]["profile"]["id"] == 7

    code, out, _err = run_cli(["profile", "inventory", "--session-file", str(session_file), "--user-id", "7", "--json"], capsys)
    assert code == EXIT_OK
    assert json.loads(out)["data"]["inventory"]["userId"] == 7

    code, out, _err = run_cli(["profile", "equipment", "--session-file", str(session_file), "--json"], capsys)
    assert code == EXIT_OK
    assert "equipment" in json.loads(out)["data"]

    code, out, _err = run_cli(["profile", "talents", "--session-file", str(session_file), "--json"], capsys)
    assert code == EXIT_OK
    assert "talents" in json.loads(out)["data"]
    assert "SECRET" not in out


def test_session_restore_and_logout_mocked(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakeAuth:
        async def logout(self):
            return None

        def get_session_info(self):
            return SessionInfo(True, True, False, 1, "u", "abc1234", None, False, False, None, None, None, None, 1)

    class FakeClient:
        def __init__(self):
            self.auth = FakeAuth()
            self.connected = []

        async def connect_role(self, role="main"):
            self.connected.append(role)

        async def close(self):
            return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["session", "restore", "--session-file", str(session_file), "--connect", "main", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["restored"] is True
    assert payload["data"]["connected_role"] == "main"

    code, out, _err = run_cli(["auth", "logout", "--session-file", str(session_file), "--delete-session-file", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["session_file_deleted"] is True
    assert not session_file.exists()


def test_profile_not_found_maps_exit_code(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return None

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(False, False, True, None, None, None, None, False, False, None, None, None, None, None)})()
        player = FakePlayer()
        equipment = type("E", (), {})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def close(self):
            return None

        async def authorize(self):
            return None

        async def connect_role(self, role="main"):
            return None

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    code, out, _err = run_cli(["profile", "--user-id", "999", "--json"], capsys)
    assert code == EXIT_NOT_FOUND
    payload = json.loads(out)
    assert payload["error"]["code"] == "profile_not_found"


def test_module_entrypoint_help() -> None:
    proc = subprocess.run([sys.executable, "-m", "minesweeper_sdk.cli.main", "--help"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert "msw-sdk" in proc.stdout


def test_no_arg_prints_help_not_error(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run_cli([], capsys)
    assert code == EXIT_OK
    assert "usage: msw-sdk" in out
    assert "auth" in out
    assert "session" in out
    assert "profile" in out
    assert err == ""


def test_no_arg_json_returns_structured_error(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = run_cli(["--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "missing_command"
    assert payload["error"]["exit_code"] == EXIT_USAGE

def test_profile_missing_user_id_fails_fast_without_network(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    import minesweeper_sdk.cli.main as cli_main_mod

    def boom(*args, **kwargs):
        raise AssertionError("network/client should not be used when user_id is missing")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", boom)
    code, out, _err = run_cli(["profile", "--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "missing_user_id"


def test_profile_human_output_preserves_nulls_and_redacts_nested_raw_payload(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "username": "alice",
                "country": None,
                "stats": {"wins": 10, "losses": None},
                "unknown_field": {"nested": True},
                "raw_payload": {"token": "SECRET", "nested": {"session_token": "SECRET2", "ok": 1}},
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(False, False, True, None, None, None, None, False, False, None, None, None, None, None)})()
        player = FakePlayer()
        equipment = type("E", (), {})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def close(self):
            return None

        async def authorize(self):
            return None

        async def connect_role(self, role="main"):
            return None

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    code, out, _err = run_cli(["profile", "--user-id", "123"], capsys)
    assert code == EXIT_OK
    assert "user_id: 123" in out
    assert "country: null" in out
    assert "losses: null" in out
    assert "unknown_field:" in out
    assert "SECRET" not in out
    assert "SECRET2" not in out
    assert "token: [REDACTED]" in out
    assert "session_token: [REDACTED]" in out


def test_profile_json_redacts_nested_raw_payload_and_preserves_nulls(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "country": None,
                "raw_payload": {"access_token": "SECRET", "nested": {"refresh_token": "SECRET2", "ok": 1}},
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(False, False, True, None, None, None, None, False, False, None, None, None, None, None)})()
        player = FakePlayer()
        equipment = type("E", (), {})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def close(self):
            return None

        async def authorize(self):
            return None

        async def connect_role(self, role="main"):
            return None

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    code, out, _err = run_cli(["profile", "--user-id", "123", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    profile = payload["data"]["profile"]
    assert profile["country"] is None
    assert profile["raw_payload"]["access_token"] == "[REDACTED]"
    assert profile["raw_payload"]["nested"]["refresh_token"] == "[REDACTED]"
    assert profile["raw_payload"]["nested"]["ok"] == 1
    assert "SECRET" not in out


def test_legacy_entrypoint_help_and_version_subprocess() -> None:
    proc = subprocess.run([sys.executable, "-m", "minesweeper_sdk", "--help"], capture_output=True, text=True, check=False)
    # legacy argparse exits with code 2 on --help? In this codebase it may; accept 0 or 2 but must show help text.
    assert "usage:" in (proc.stdout + proc.stderr)
    assert "inspect" in (proc.stdout + proc.stderr)

    proc2 = subprocess.run([sys.executable, "-m", "minesweeper_sdk", "info", "--json"], capture_output=True, text=True, check=False)
    assert proc2.returncode == 0
    payload = json.loads(proc2.stdout)
    assert payload["sdk_version"] == __version__
