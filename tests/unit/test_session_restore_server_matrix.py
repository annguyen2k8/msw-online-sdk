import pytest

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig
from minesweeper_sdk import server_selection as ss
from minesweeper_sdk.auth.persistence import save_session_file


class _DummyHttpSession:
    closed = False

    async def close(self):
        self.closed = True


def _patch_probe_ok(monkeypatch, ok_node="lon2"):
    async def fake_probe(session, node, **kwargs):
        ok = node.node_id == ok_node
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, ok, "http_ping", (10.0,) if ok else (), 10.0 if ok else None, 10.0 if ok else None, 10.0 if ok else None, 0 if ok else 1, 1)

    monkeypatch.setattr(ss, "probe_node", fake_probe)


@pytest.mark.asyncio
async def test_from_session_file_without_server_override_preserves_preference(tmp_path, monkeypatch):
    session_file = tmp_path / "sess.json"
    save_session_file(session_file, device_id="dev1234", session_token="tok")

    async def fake_restore(self, path):
        self.state._session_token = "tok"
        self.state._ticket = "t"
        self.state.ticket_expires_at_ms = 9999999999999
        self.state.user_id = 12
        self.state.username = "u"
        self.state.revoked = False
        return self.get_session_info()

    monkeypatch.setattr("minesweeper_sdk.client.AuthorizationManager.restore_session", fake_restore)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual", preferred_server="lon2"))
    client = await MinesweeperClient.from_session_file(session_file, config=cfg)
    try:
        assert client.auth.is_authenticated
        assert client.server_preference == "lon2"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_from_session_file_explicit_server_override_no_apply(tmp_path, monkeypatch):
    _patch_probe_ok(monkeypatch, ok_node="lon2")
    session_file = tmp_path / "sess.json"
    save_session_file(session_file, device_id="dev1234", session_token="tok")

    async def fake_restore(self, path):
        self.state._session_token = "tok"
        self.state._ticket = "t"
        self.state.ticket_expires_at_ms = 9999999999999
        self.state.user_id = 12
        self.state.username = "u"
        self.state.revoked = False
        return self.get_session_info()

    monkeypatch.setattr("minesweeper_sdk.client.AuthorizationManager.restore_session", fake_restore)
    client = await MinesweeperClient.from_session_file(session_file, game_server="lon2", apply_server=False)
    try:
        assert client.server_preference == "lon2"
        assert client.resolved_game_instance == "lon2"
        assert client.roles.get_connection("game") is None
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_manual_select_unavailable_server_does_not_switch_or_clear_auth(monkeypatch):
    async def fake_probe(session, node, **kwargs):
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, False, "http_ping", (), None, None, None, 1, 1, "timeout")

    monkeypatch.setattr(ss, "probe_node", fake_probe)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "tok"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.username = "u"
        client.auth.state.revoked = False
        client.roles.set_selected_game_node("lon2", resolved_instance="lon2")

        decision = await client.set_game_server("ams2", apply=False)
        assert decision.fallback_required is True
        assert decision.selected_node is None
        # No implicit switch from existing selected node
        assert client.selected_game_server == "lon2"
        assert client.auth.is_authenticated


@pytest.mark.asyncio
async def test_set_game_server_apply_failure_preserves_auth_and_marks_needs_apply(monkeypatch):
    _patch_probe_ok(monkeypatch, ok_node="lon2")
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "tok"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.username = "u"
        client.auth.state.revoked = False
        client._http_session = _DummyHttpSession()  # type: ignore[assignment]
        events = []
        client.events.subscribe("server_selection_apply_failed", lambda name, p: events.append(p))

        async def boom(*args, **kwargs):
            raise RuntimeError("connect failed")

        monkeypatch.setattr(client, "connect_role", boom)

        with pytest.raises(RuntimeError, match="connect failed"):
            await client.set_game_server("lon2", apply=True)

        assert client.auth.is_authenticated
        assert client.auth.state._session_token == "tok"
        assert client.server_preference == "lon2"
        assert client._server_preference_needs_apply is True
        assert events and events[0]["session_portability"] == "UNKNOWN"


@pytest.mark.asyncio
async def test_set_game_server_apply_failure_does_not_switch_selected_game_node_on_failed_target(monkeypatch):
    _patch_probe_ok(monkeypatch, ok_node="ams2")
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "tok"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.username = "u"
        client.auth.state.revoked = False
        old_session = client._http_session
        client._http_session = _DummyHttpSession()  # type: ignore[assignment]
        if old_session is not None and not old_session.closed:
            await old_session.close()
        client.roles.set_selected_game_node("lon2", resolved_instance="lon2")

        async def boom(*args, **kwargs):
            raise RuntimeError("connect failed")

        monkeypatch.setattr(client, "connect_role", boom)
        with pytest.raises(RuntimeError):
            await client.set_game_server("ams2", apply=True)

        # Preference moved to requested server, but apply failed; no implicit fallback switch
        assert client.server_preference == "ams2"
        assert client._server_preference_needs_apply is True
        assert client.auth.is_authenticated


def test_session_file_with_unknown_extra_fields_still_loads(tmp_path):
    # Session schema currently supports only device_id/session_token.
    # Extra fields (including hypothetical server metadata) are ignored by loader.
    p = tmp_path / "sess.json"
    p.write_text('{"device_id":"dev1234","session_token":"tok","server_id":"lon2","game_server":"lon2"}', encoding="utf-8")
    from minesweeper_sdk.auth.persistence import load_session_file
    loaded = load_session_file(p)
    assert loaded.device_id == "dev1234"
    assert loaded._session_token == "tok"
