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

def test_profile_missing_user_id_fails_fast_without_network(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import minesweeper_sdk.cli.main as cli_main_mod

    def boom(*args, **kwargs):
        raise AssertionError("network/client should not be used when user_id is missing")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", boom)
    monkeypatch.setattr(cli_main_mod, "DEFAULT_SESSION_FILE", tmp_path / "no-default-session.json")
    code, out, _err = run_cli(["profile", "--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "missing_user_id"


def test_profile_uses_default_session_when_user_id_missing(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    default_session = tmp_path / "default-session.json"
    save_session_file(default_session, device_id="abc1234", session_token="SECRET")
    used: dict[str, Any] = {}

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            used["profile_user_id"] = user_id
            return {"id": user_id, "username": "alice", "raw_payload": {"session_token": "SECRET"}}

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 77, "alice", "abc1234", None, False, False, None, None, None, None, 11)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def close(self):
            return None
        async def connect_role(self, role="main"):
            used["connect_role"] = role

    async def fake_from_session_file(path):
        used["session_path"] = str(path)
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "DEFAULT_SESSION_FILE", default_session)
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["profile", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["user_id"] == 77
    assert payload["data"]["user_id_source"] == "default_session_file"
    assert payload["data"]["session_source"] == "default_session_file"
    assert payload["data"]["profile"]["raw_payload"]["session_token"] == "[REDACTED]"
    assert "SECRET" not in out
    assert used["session_path"] == str(default_session)
    assert used["profile_user_id"] == 77


def test_profile_prefers_explicit_user_id_over_session(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")
    used: dict[str, Any] = {"constructed": False}

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            used["profile_user_id"] = user_id
            return {"id": user_id}

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: (_ for _ in ()).throw(AssertionError("session identity must not be used when --user-id is explicit"))})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def close(self):
            return None
        async def connect_role(self, role="main"):
            return None

    def fake_client_ctor(*args, **kwargs):
        used["constructed"] = True
        class Ctx:
            auth = FakeClient.auth
            player = FakeClient.player
            equipment = FakeClient.equipment
            async def __aenter__(self_non):
                return self_non
            async def __aexit__(self_non, *a):
                return None
            async def authorize(self_non):
                return None
            async def connect_role(self_non, role="main"):
                return None
            async def close(self_non):
                return None
        return Ctx()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", fake_client_ctor)

    code, out, _err = run_cli(["profile", "--user-id", "999", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["user_id"] == 999
    assert payload["data"]["user_id_source"] == "user_id"
    assert payload["data"]["session_file"] is None
    assert used["profile_user_id"] == 999
    assert used["constructed"] is True


def test_profile_uses_custom_session_file_for_identity(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    session_file = tmp_path / "custom.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")
    used: dict[str, Any] = {}

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            used["profile_user_id"] = user_id
            return {"id": user_id}

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 55, "u", "abc1234", None, False, False, None, None, None, None, 11)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def close(self):
            return None
        async def connect_role(self, role="main"):
            return None

    async def fake_from_session_file(path):
        used["path"] = str(path)
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["profile", "--session-file", str(session_file), "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["user_id"] == 55
    assert payload["data"]["session_source"] == "session_file"
    assert used["path"] == str(session_file)
    assert "SECRET" not in out


def test_profile_invalid_or_expired_session_returns_auth_error(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import minesweeper_sdk.cli.main as cli_main_mod
    from minesweeper_sdk.exceptions import SessionExpiredError

    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    code, out, _err = run_cli(["profile", "--session-file", str(bad), "--json"], capsys)
    assert code == EXIT_AUTH
    payload = json.loads(out)
    assert payload["ok"] is False

    expired = tmp_path / "expired.json"
    save_session_file(expired, device_id="abc1234", session_token="SECRET")

    async def expired_restore(path):
        raise SessionExpiredError("Session token is expired or revoked; authenticated session could not be restored")

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(expired_restore)}))
    code, out, _err = run_cli(["profile", "--session-file", str(expired), "--json"], capsys)
    assert code == EXIT_AUTH
    payload = json.loads(out)
    assert payload["error"]["code"] == "session_expired"
    assert "SECRET" not in out


def test_profile_session_without_user_id_returns_clear_error(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    session_file = tmp_path / "session.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, None, "u", "abc1234", None, False, False, None, None, None, None, 11)})()
        player = type("P", (), {"get_profile": lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("profile lookup should not run without user_id"))})()
        equipment = type("E", (), {})()
        async def close(self):
            return None
        async def connect_role(self, role="main"):
            return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["profile", "--session-file", str(session_file), "--json"], capsys)
    assert code == EXIT_USAGE
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "missing_user_id"
    assert "user_id" in payload["error"]["message"]
    assert "SECRET" not in out


def test_profile_subcommands_share_identity_resolution(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    default_session = tmp_path / "default-session.json"
    save_session_file(default_session, device_id="abc1234", session_token="SECRET")
    used: dict[str, Any] = {"inventory_user_ids": []}

    class FakeEquipment:
        async def get_user_items(self, user_id, timeout=None):
            used["inventory_user_ids"].append(user_id)
            return {"userId": user_id}
        async def get_equipment_data(self, timeout=None):
            return {"slots": []}
        async def get_talents_data(self, timeout=None):
            return {"nodes": []}

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            used["show_user_id"] = user_id
            return {"id": user_id}

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 77, "alice", "abc1234", None, False, False, None, None, None, None, 11)})()
        player = FakePlayer()
        equipment = FakeEquipment()
        async def close(self):
            return None
        async def connect_role(self, role="main"):
            used.setdefault("connect_roles", []).append(role)

    async def fake_from_session_file(path):
        used.setdefault("paths", []).append(str(path))
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "DEFAULT_SESSION_FILE", default_session)
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, _err = run_cli(["profile", "show", "--json"], capsys)
    assert code == EXIT_OK
    assert json.loads(out)["data"]["user_id"] == 77

    code, out, _err = run_cli(["profile", "inventory", "--json"], capsys)
    assert code == EXIT_OK
    assert json.loads(out)["data"]["user_id"] == 77

    code, out, _err = run_cli(["profile", "equipment", "--json"], capsys)
    assert code == EXIT_OK
    assert json.loads(out)["data"]["session_source"] == "default_session_file"

    code, out, _err = run_cli(["profile", "talents", "--json"], capsys)
    assert code == EXIT_OK
    assert json.loads(out)["data"]["session_source"] == "default_session_file"

    assert used["show_user_id"] == 77
    assert used["inventory_user_ids"] == [77]
    assert all(p == str(default_session) for p in used["paths"])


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


def test_profile_human_output_is_name_first_and_grouped(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "username": "Anzuno",
                "country": "VN",
                "online": False,
                "user_stat": {
                    "games": 5752,
                    "winsAll": 1007,
                    "mastery1": 80,
                    "mastery1Time": 16060,
                    "ws1": 18,
                    "ws1Time": 22834,
                    "arenaPoints": 6,
                    "arenaDuration": 8307807,
                    "items": {
                        "1": 3,      # Topaz
                        "17": 3,     # Rare parts
                        "42": 75,    # Copper arena coins
                        "32": 2,     # unknown/unmapped in catalog
                        "456382710": 1,  # encoded equipment
                    },
                    "eq": {
                        "0": 456382710,
                        "3": 148103238,
                        "4": None,
                    },
                    "boosts": {"456382710": 1803883465739},
                },
                "raw_payload": {"token": "SECRET"},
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
    code, out, err = run_cli(["profile", "--user-id", "36688562"], capsys)
    assert code == EXIT_OK
    assert err == ""
    # grouped/name-first
    assert "Profile (name-first summary)" in out
    assert "Identity:" in out
    assert "General Statistics:" in out
    assert "Mastery:" in out
    assert "Win Streaks:" in out
    assert "Arena:" in out
    assert "Equipped Items:" in out
    assert "Gems:" in out
    # resolved names present
    assert "Topaz" in out
    assert "Rare parts" in out
    assert "Copper arena coins" in out
    assert "Rare Engine" in out
    assert "Rare Radar" in out
    # unknown is explicit, not fabricated
    assert "Unknown" in out
    assert "(ID: 32)" in out
    # no numeric-id-as-name-only lines for known items; names come first
    assert "Engine: Rare Engine" in out
    # raw/redacted details still present
    assert "Raw details (redacted):" in out
    assert "token: [REDACTED]" in out
    assert "SECRET" not in out
    # quantities shown
    assert "x3" in out
    assert "x75" in out


def test_profile_human_output_unknown_and_unresolved_do_not_fabricate(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "username": "u",
                "user_stat": {
                    "items": {"32": 2, "59": 1},
                    "eq": {"0": 99999999999999999999, "1": None},
                },
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(False, False, True, None, None, None, None, False, False, None, None, None, None, None)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return None
        async def close(self): return None
        async def authorize(self): return None
        async def connect_role(self, role="main"): return None

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    code, out, _err = run_cli(["profile", "--user-id", "1"], capsys)
    assert code == EXIT_OK
    # unresolved/unknown must be explicit labels with ID
    assert "Unknown" in out
    assert "(ID: 32)" in out
    assert "(ID: 59)" in out
    assert "(ID: 99999999999999999999)" in out
    # must not invent a fake pretty name
    assert "Magic" not in out
    assert "Sword" not in out


def test_profile_json_preserves_raw_ids_and_provenance_fields(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "user_stat": {
                    "items": {"1": 3, "999999": 2},
                    "eq": {"0": 456382710},
                },
                "raw_payload": {"keep": "yes", "token": "SECRET"},
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(False, False, True, None, None, None, None, False, False, None, None, None, None, None)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return None
        async def close(self): return None
        async def authorize(self): return None
        async def connect_role(self, role="main"): return None

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", FakeClient)
    code, out, _err = run_cli(["profile", "--user-id", "7", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    profile = payload["data"]["profile"]
    # raw IDs preserved
    assert profile["user_stat"]["items"]["1"] == 3
    assert profile["user_stat"]["items"]["999999"] == 2
    assert profile["user_stat"]["eq"]["0"] == 456382710
    # raw payload preserved (but redacted for sensitive keys)
    assert profile["raw_payload"]["keep"] == "yes"
    assert profile["raw_payload"]["token"] == "[REDACTED]"
    # no display-only mutation of JSON schema
    assert "display_name" not in profile["user_stat"]["items"]


def test_profile_inventory_human_output_name_first(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakeEquipment:
        async def get_user_items(self, user_id, timeout=None):
            return {"userId": user_id, "userCoins": 10, "items": {"1": 2, "32": 1}, "eq": {"0": 456382710}}
        async def get_equipment_data(self, timeout=None):
            return {}
        async def get_talents_data(self, timeout=None):
            return {}

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 7, "u", "abc1234", None, False, False, None, None, None, None, 1)})()
        player = type("P", (), {})()
        equipment = FakeEquipment()
        async def close(self): return None
        async def connect_role(self, role="main"): return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod
    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))

    code, out, err = run_cli(["profile", "inventory", "--session-file", str(session_file), "--user-id", "7"], capsys)
    assert code == EXIT_OK
    assert err == ""
    assert "Inventory (name-first summary)" in out
    assert "Topaz" in out
    assert "Unknown item (ID: 32)" in out
    assert "Rare Engine" in out
    assert "SECRET" not in out

    # JSON mode remains structured and raw
    code, out, _err = run_cli(["profile", "inventory", "--session-file", str(session_file), "--user-id", "7", "--json"], capsys)
    assert code == EXIT_OK
    payload = json.loads(out)
    assert payload["data"]["inventory"]["items"]["1"] == 2
    assert payload["data"]["inventory"]["items"]["32"] == 1
