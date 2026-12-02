"""Tests for v0.8.0 DX improvements: domain subscriptions, async stream, client.connect(), and CLI."""

import asyncio
from contextlib import aclosing
import json
from pathlib import Path

import pytest

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    PushEvent,
    SessionExpiredError,
    save_session_file,
)
from minesweeper_sdk.__main__ import main as cli_main


@pytest.mark.asyncio
async def test_event_domain_subscription_and_async_stream() -> None:
    client = MinesweeperClient()
    disp = client.events

    chat_events: list[PushEvent] = []
    unsub = disp.subscribe_domain("chat", chat_events.append)
    assert disp.subscriber_count == 1

    await disp.dispatch("ContactsEvent", [{"id": 1}])
    await disp.dispatch("QuestCompletedEvent", {"id": 2})
    assert len(chat_events) == 1
    assert chat_events[0].event_name == "ContactsEvent"

    unsub()
    assert disp.subscriber_count == 0

    # Async stream with automatic unsubscribe on break
    streamed: list[PushEvent] = []

    async def consumer() -> None:
        async with aclosing(disp.stream(domain="quests")) as events:
            async for ev in events:
                streamed.append(ev)
                if len(streamed) >= 2:
                    break

    task = asyncio.create_task(consumer())
    await asyncio.sleep(0.01)
    assert disp.subscriber_count == 1
    await disp.dispatch("QuestCompletedEvent", {"id": 10})
    await disp.dispatch("ContactsEvent", [])
    await disp.dispatch("QuestCompletedEvent", {"id": 11})
    await task
    assert len(streamed) == 2
    assert disp.subscriber_count == 0
    await client.close()


@pytest.mark.asyncio
async def test_unified_client_connect_and_session_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from minesweeper_sdk.transport.http import HttpBootstrapClient

    sf = tmp_path / "sess.json"
    save_session_file(sf, device_id="dx00001", session_token="secret_tok_dx")

    async def fake_auth(self, _http, *, session_token: str, device_id: str, fingerprint: str):
        if session_token == "secret_tok_dx":
            return {
                "ticket": "t",
                "session": session_token,
                "sessionId": 808,
                "userId": 12,
                "user": {"username": "dx_user"},
                "ticketExpiresAt": 9999999999000,
            }
        return {
            "ticket": "gt",
            "session": "gs",
            "sessionId": 1,
            "userId": 10,
            "user": {"username": None},
            "ticketExpiresAt": 9999999999000,
        }

    monkeypatch.setattr(HttpBootstrapClient, "authorize", fake_auth)

    async with MinesweeperClient(ClientConfig(auth=AuthConfig(device_id="dx00001"))) as client:
        connected_roles: list[str] = []

        async def fake_connect_role(role: str = "main", *, node: str | None = None) -> None:
            connected_roles.append(role)

        client.connect_role = fake_connect_role  # type: ignore[method-assign]
        info = await client.connect(session_file=sf)
        assert info.authenticated is True
        assert info.session_id == 808
        assert connected_roles == ["main"]

    # Expired token via connect(session_file=...) must not fall back to guest
    save_session_file(sf, device_id="dx00001", session_token="expired_tok")
    async with MinesweeperClient() as client2:
        with pytest.raises(SessionExpiredError):
            await client2.connect(session_file=sf)


def test_official_cli_info_auth_and_session_inspect(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli_main(["info", "--json"]) == 0
    info_out = json.loads(capsys.readouterr().out)
    assert info_out["total_controllers"] == 250
    assert "sdk_version" in info_out

    assert cli_main(["auth", "status", "--json"]) == 0
    auth_out = json.loads(capsys.readouterr().out)
    assert auth_out["authenticated"] is False

    sf = tmp_path / "cli_sess.json"
    secret = "super_secret_cli_token_999"
    save_session_file(sf, device_id="cli0001", session_token=secret)
    assert cli_main(["session", "inspect", str(sf), "--json"]) == 0
    sess_out_raw = capsys.readouterr().out
    assert secret not in sess_out_raw
    sess_out = json.loads(sess_out_raw)
    assert sess_out == {"device_id": "cli0001", "has_session_token": True}

    # Missing session file -> non-zero exit code
    assert cli_main(["session", "inspect", str(tmp_path / "missing.json")]) == 1
    capsys.readouterr()

    # Existing inspect command remains compatible
    assert cli_main(["inspect"]) == 0
    insp_out = json.loads(capsys.readouterr().out)
    assert insp_out["total_controllers"] == 250
