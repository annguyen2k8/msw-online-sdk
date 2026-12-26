import pytest

from minesweeper_sdk import ClientConfig, ServerSelectionConfig
from minesweeper_sdk.auth.session import SessionState
from minesweeper_sdk.events.dispatcher import EventDispatcher
from minesweeper_sdk.events.registry import EventRegistry
from minesweeper_sdk.roles.connection import RoleConnection
from minesweeper_sdk.roles.manager import RoleManager
from minesweeper_sdk.rpc.correlation import PendingRequestTracker
from minesweeper_sdk.schemas.loader import SchemaLoader
from minesweeper_sdk.server_selection import GameServerCatalog, RoleEndpointResolver


class _DummyAuth:
    def __init__(self, user_id=12):
        self.state = SessionState(device_id="dev1234")
        self.state.user_id = user_id
        self.state._ticket = "t"
        self.state._session_token = "s"
        self.state.ticket_expires_at_ms = 9999999999999
        self.state.revoked = False


class _DummyHttpSession:
    closed = False


def _mk_manager(*, environment="production", base_domain="minesweeper.online", ws_path="/mine-websocket", base_url="https://minesweeper.online"):
    cfg = ClientConfig(
        base_url=base_url,
        ws_path=ws_path,
        server_selection=ServerSelectionConfig(environment=environment, base_domain=base_domain),
    )
    auth = _DummyAuth()
    tracker = PendingRequestTracker()
    loader = SchemaLoader(cfg.protocol_root)
    events = EventDispatcher(EventRegistry(loader.load_events()))
    mgr = RoleManager(config=cfg, auth_manager=auth, tracker=tracker, event_dispatcher=events)
    return cfg, mgr, auth


@pytest.mark.asyncio
async def test_role_manager_uses_resolver_ws_url_custom_base_domain_and_ws_path(monkeypatch):
    _cfg, mgr, _ = _mk_manager(environment="production", base_domain="example.test", ws_path="/ws-custom")
    captured = {}

    async def fake_connect(self, http_session, wait_authorized=True):
        captured["ws_url"] = self.transport._ws_url
        captured["node"] = self.node
        self.authorized = True
        self._authorized_event.set()

    monkeypatch.setattr(RoleConnection, "connect", fake_connect)

    conn = await mgr.connect_role("main", _DummyHttpSession(), wait_authorized=False)
    assert conn.node == "main3"
    assert captured["ws_url"] == "wss://main3.example.test/ws-custom/?EIO=4&transport=websocket"


@pytest.mark.asyncio
async def test_role_manager_game_role_uses_resolver_ws_url_for_resolved_instance(monkeypatch):
    _cfg, mgr, _ = _mk_manager(environment="production", base_domain="example.test", ws_path="/ws-custom")
    mgr.set_selected_game_node("lon2", resolved_instance="lon2")
    captured = {}

    async def fake_connect(self, http_session, wait_authorized=True):
        captured["ws_url"] = self.transport._ws_url
        captured["node"] = self.node

    monkeypatch.setattr(RoleConnection, "connect", fake_connect)

    conn = await mgr.connect_role("game", _DummyHttpSession(), wait_authorized=False)
    assert conn.node == "lon2"
    assert captured["ws_url"] == "wss://lon2.example.test/ws-custom/?EIO=4&transport=websocket"


@pytest.mark.asyncio
async def test_role_manager_localhost_base_uses_local_transport_url(monkeypatch):
    _cfg, mgr, _ = _mk_manager(
        environment="development",
        base_domain="localhost",
        ws_path="/mine-websocket",
        base_url="http://127.0.0.1:9000",
    )
    captured = {}

    async def fake_connect(self, http_session, wait_authorized=True):
        captured["ws_url"] = self.transport._ws_url

    monkeypatch.setattr(RoleConnection, "connect", fake_connect)

    await mgr.connect_role("main", _DummyHttpSession(), wait_authorized=False)
    assert captured["ws_url"] == "ws://127.0.0.1:9000/mine-websocket/?EIO=4&transport=websocket"


def test_role_endpoint_resolver_respects_environment_base_domain_ws_path():
    cfg = ClientConfig(server_selection=ServerSelectionConfig(environment="development", base_domain="localhost"), ws_path="/ws-dev")
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="development", base_domain="localhost", ws_path="/ws-dev")
    resolver = RoleEndpointResolver(catalog=catalog, environment="development", base_domain="localhost", ws_path="/ws-dev")
    ep = resolver.resolve("main", user_id=12)
    assert ep.node_id == "main1"
    assert ep.ws_url == "ws://main1.localhost/ws-dev/?EIO=4&transport=websocket"
