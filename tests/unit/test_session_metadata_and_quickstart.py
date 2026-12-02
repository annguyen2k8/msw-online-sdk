"""Regression tests for quickstart service calls, session_id metadata, redaction, and opt-in persistence."""

from pathlib import Path
import stat
import time

import pytest

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    ClientConfig,
    MinesweeperClient,
    StoredSession,
    load_session_file,
    save_session_file,
)


class _DummyHttpSession:
    closed = False


def test_quickstart_uses_leaderboards_not_player_for_online_count() -> None:
    """Prevent regression of AttributeError in examples/auth/authenticated_quickstart.py."""
    client = MinesweeperClient()
    assert hasattr(client.leaderboards, "get_players_online_count")
    assert not hasattr(client.player, "get_players_online_count")

    src = (Path(__file__).resolve().parents[2] / "examples" / "auth" / "authenticated_quickstart.py").read_text(
        encoding="utf-8"
    )
    assert "client.leaderboards.get_players_online_count()" in src
    assert "client.player.get_players_online_count" not in src


@pytest.mark.asyncio
async def test_session_info_exposes_non_secret_session_id_and_redacts_secrets() -> None:
    future_exp = int((time.time() + 300) * 1000)
    secret_session = "secret_sess_tok_xyz"
    secret_ticket = "secret_ticket_xyz"

    cfg = ClientConfig(auth=AuthConfig(device_id="meta001"))
    client = MinesweeperClient(cfg)

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        return {
            "ticket": secret_ticket,
            "session": secret_session,
            "sessionId": 987654,
            "userId": 42,
            "user": {"username": "meta_user"},
            "isPremium": False,
            "isPro": True,
            "ticketExpiresAt": future_exp,
        }

    client.auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    client.auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=lambda *_args: None,  # type: ignore[arg-type]
        disconnect_all=lambda: None,  # type: ignore[arg-type]
    )

    info = await client.auth.initialize()
    assert info.session_id == 987654
    assert info.user_id == 42
    assert info.username == "meta_user"
    assert info.authenticated is True
    assert not hasattr(info, "session_token")
    assert not hasattr(info, "ticket")
    assert secret_session not in repr(info)
    assert secret_ticket not in repr(info)
    assert secret_session not in repr(client.auth.state)
    assert secret_ticket not in repr(client.auth.state)
    await client.close()


@pytest.mark.asyncio
async def test_opt_in_session_persistence_0600_and_restore(tmp_path: Path) -> None:
    future_exp = int((time.time() + 300) * 1000)
    secret_session = "persist_sess_secret_001"
    session_file = tmp_path / "nested" / "session.json"

    cfg = ClientConfig(auth=AuthConfig(device_id="pers001"))
    client = MinesweeperClient(cfg)

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        return {
            "ticket": "tkt_1",
            "session": session_token or secret_session,
            "sessionId": 555,
            "userId": 77,
            "user": {"username": "persisted_user"},
            "ticketExpiresAt": future_exp,
        }

    client.auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    client.auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=lambda *_args: None,  # type: ignore[arg-type]
        disconnect_all=lambda: None,  # type: ignore[arg-type]
    )

    # Cannot save before active session
    with pytest.raises(AuthorizationError):
        client.auth.save_session(session_file)
    assert not session_file.exists()

    await client.auth.initialize()
    saved = client.auth.save_session(session_file)
    assert saved == session_file
    assert stat.S_IMODE(session_file.stat().st_mode) == 0o600

    loaded = load_session_file(session_file)
    assert isinstance(loaded, StoredSession)
    assert loaded.device_id == "pers001"
    assert secret_session not in repr(loaded)
    assert secret_session not in str(loaded)

    restored_cfg = loaded.to_auth_config()
    assert restored_cfg.device_id == "pers001"
    assert restored_cfg.session_token == secret_session

    # Direct helper validation
    with pytest.raises(AuthorizationError):
        save_session_file(session_file, device_id="short", session_token="tok")

    await client.close()


@pytest.mark.asyncio
async def test_from_session_file_restores_authenticated_client_and_rejects_expired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    future_exp = int((time.time() + 300) * 1000)
    secret_session = "restore_sess_tok_777"
    session_file = tmp_path / "restore.json"
    save_session_file(session_file, device_id="rest001", session_token=secret_session)

    # 1) Valid authenticated /authorize response -> client restored without login/OTP
    async def valid_authorize(self, _http_session, *, session_token: str, device_id: str, fingerprint: str):
        assert session_token == secret_session
        assert device_id == "rest001"
        return {
            "ticket": "tkt_restored",
            "session": secret_session,
            "sessionId": 3210,
            "userId": 99,
            "user": {"username": "restored_player"},
            "isPremium": True,
            "ticketExpiresAt": future_exp,
        }

    from minesweeper_sdk.transport.http import HttpBootstrapClient

    monkeypatch.setattr(HttpBootstrapClient, "authorize", valid_authorize)
    client = await MinesweeperClient.from_session_file(session_file)
    try:
        assert client.auth.is_authenticated is True
        info = client.auth.get_session_info()
        assert info.username == "restored_player"
        assert info.session_id == 3210
        assert info.user_id == 99
        assert secret_session not in repr(info)
    finally:
        await client.close()

    # 2) Expired/revoked token where /authorize falls back to guest -> must raise SessionExpiredError, no guest fallback
    from minesweeper_sdk import SessionExpiredError

    async def guest_fallback_authorize(self, _http_session, *, session_token: str, device_id: str, fingerprint: str):
        return {
            "ticket": "guest_tkt",
            "session": "guest_sess",
            "sessionId": 1,
            "userId": 1000,
            "user": {"username": None},
            "ticketExpiresAt": future_exp,
        }

    monkeypatch.setattr(HttpBootstrapClient, "authorize", guest_fallback_authorize)
    with pytest.raises(SessionExpiredError, match="expired or revoked"):
        await MinesweeperClient.from_session_file(session_file)


@pytest.mark.asyncio
async def test_session_file_malformed_and_guest_save_rejected(tmp_path: Path) -> None:
    # Malformed JSON
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(AuthorizationError, match="Invalid JSON"):
        load_session_file(bad_json)

    # Missing fields / wrong device_id length
    bad_dev = tmp_path / "bad_dev.json"
    bad_dev.write_text('{"device_id": "abc", "session_token": "tok"}', encoding="utf-8")
    with pytest.raises(AuthorizationError, match="7-character"):
        load_session_file(bad_dev)

    # Missing file
    with pytest.raises(AuthorizationError, match="Failed to read"):
        load_session_file(tmp_path / "missing.json")

    # Guest session cannot overwrite session file via save_session()
    future_exp = int((time.time() + 300) * 1000)
    client = MinesweeperClient(ClientConfig(auth=AuthConfig(device_id="gst0001")))

    async def guest_auth(_http, *, session_token: str, device_id: str, fingerprint: str):
        return {
            "ticket": "gt",
            "session": "gs",
            "sessionId": 12,
            "userId": 500,
            "user": {"username": None},
            "ticketExpiresAt": future_exp,
        }

    client.auth._http.authorize = guest_auth  # type: ignore[method-assign]
    client.auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=lambda *_args: None,  # type: ignore[arg-type]
        disconnect_all=lambda: None,  # type: ignore[arg-type]
    )
    await client.auth.initialize()
    target = tmp_path / "should_not_exist.json"
    with pytest.raises(AuthorizationError, match="authentication has not completed"):
        client.auth.save_session(target)
    assert not target.exists()
    await client.close()
