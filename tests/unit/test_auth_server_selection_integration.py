import pytest

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig
from minesweeper_sdk import server_selection as ss


class _DummyHttpSession:
    closed = False

    async def close(self):
        self.closed = True


def _patch_probe_ok(monkeypatch, node_id: str = "lon2"):
    async def fake_probe(session, node, **kwargs):
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, True, "http_ping", (10.0,), 10.0, 10.0, 10.0, 0, 1)

    monkeypatch.setattr(ss, "probe_node", fake_probe)
    return node_id


@pytest.mark.asyncio
async def test_connect_accepts_game_server_preference_before_auth(monkeypatch):
    _patch_probe_ok(monkeypatch)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        calls = []

        async def fake_initialize():
            calls.append("init")
            client.auth.state._session_token = "s"
            client.auth.state._ticket = "t"
            client.auth.state.ticket_expires_at_ms = 9999999999999
            client.auth.state.user_id = 12
            client.auth.state.revoked = False
            return client.auth.get_session_info()

        async def fake_connect_role(role="main", node=None):
            calls.append((role, node, client.server_preference, client.selected_game_server))
            return None

        monkeypatch.setattr(client.auth, "initialize", fake_initialize)
        monkeypatch.setattr(client, "connect_role", fake_connect_role)

        info = await client.connect(role="main", game_server="lon2", apply_server=False)

        assert info is not None
        assert client.server_preference == "lon2"
        assert calls[0] == "init"
        assert calls[1][0] == "main"
        assert calls[1][2] == "lon2"


@pytest.mark.asyncio
async def test_connect_game_role_uses_selected_game_server(monkeypatch):
    _patch_probe_ok(monkeypatch)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "s"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.revoked = False
        client._http_session = _DummyHttpSession()  # type: ignore[assignment]

        connected = {}

        async def fake_roles_connect(role, http_session, node=None, wait_authorized=True):
            connected["role"] = role
            connected["node"] = node
            return object()

        monkeypatch.setattr(client.roles, "connect_role", fake_roles_connect)
        info = await client.connect(role="game", game_server="lon2", apply_server=False)
        assert info is not None
        assert connected["role"] == "game"
        assert connected["node"] == "lon2"
        assert client.server_preference == "lon2"
        assert client.selected_game_server == "lon2"
        assert client.resolved_game_instance == "lon2"


@pytest.mark.asyncio
async def test_from_session_file_accepts_game_server_and_connect_role(tmp_path, monkeypatch):
    _patch_probe_ok(monkeypatch)
    session_file = tmp_path / "sess.json"
    session_file.write_text('{"device_id":"dev1234","session_token":"tok"}', encoding="utf-8")

    async def fake_restore(self, path):
        self.state._session_token = "tok"
        self.state._ticket = "t"
        self.state.ticket_expires_at_ms = 9999999999999
        self.state.user_id = 12
        self.state.username = "u"
        self.state.revoked = False
        return self.get_session_info()

    connected = []

    async def fake_connect_role(self, role="main", node=None):
        connected.append((role, node))
        return None

    monkeypatch.setattr("minesweeper_sdk.client.AuthorizationManager.restore_session", fake_restore)
    monkeypatch.setattr("minesweeper_sdk.client.MinesweeperClient.connect_role", fake_connect_role)

    client = await MinesweeperClient.from_session_file(
        session_file,
        game_server="lon2",
        apply_server=False,
        connect_role="main",
    )
    try:
        assert client.server_preference == "lon2"
        assert client.resolved_game_instance == "lon2"
        assert connected == [("main", None)]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_set_game_server_does_not_change_auth_endpoints(monkeypatch):
    _patch_probe_ok(monkeypatch)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "s"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.revoked = False
        main_before = client.auth.state.main_node
        hint_before = client.auth.state.hint_node

        await client.set_game_server("ams2", apply=False)

        assert client.server_preference == "ams2"
        assert client.selected_game_server == "ams2"
        assert client.auth.state.main_node == main_before
        assert client.auth.state.hint_node == hint_before
