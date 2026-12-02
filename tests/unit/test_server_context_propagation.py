import pytest

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig
from minesweeper_sdk import server_selection as ss
from minesweeper_sdk.auth.session import TwoFactorChallenge
from minesweeper_sdk.server_selection import GameServerCatalog, RoleEndpointResolver
from minesweeper_sdk.transport.http import HttpBootstrapClient


class _DummySession:
    def __init__(self):
        self.calls = []

    async def get(self, url, **kwargs):
        self.calls.append(url)
        class _Resp:
            status = 200
            headers = {"Content-Type": "text/plain"}
            async def text(self):
                return "OK"
            async def __aenter__(self):
                return self
            async def __aexit__(self, exc_type, exc, tb):
                return False
        return _Resp()


@pytest.mark.asyncio
async def test_http_and_ws_urls_follow_resolver_for_custom_env_domain_ws_path():
    cfg = ClientConfig(
        ws_path="/custom-ws",
        server_selection=ServerSelectionConfig(environment="development", base_domain="example.test"),
    )
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="development", base_domain="example.test", ws_path="/custom-ws")
    resolver = RoleEndpointResolver(catalog=catalog, environment="development", base_domain="example.test", ws_path="/custom-ws")

    main_ep = resolver.resolve("main", user_id=12)
    assert main_ep.ws_url == "ws://main1.example.test/custom-ws/?EIO=4&transport=websocket"
    assert main_ep.hostname == "main1.example.test"

    node = catalog.get("game1")
    assert node is not None
    assert node.ws_url == "ws://game1.example.test/custom-ws/?EIO=4&transport=websocket"
    assert node.ping_url == "http://game1.example.test/ping"


@pytest.mark.asyncio
async def test_production_urls_use_wss_and_https():
    cfg = ClientConfig(server_selection=ServerSelectionConfig(environment="production", base_domain="minesweeper.online"))
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production", base_domain="minesweeper.online", ws_path="/mine-websocket")
    resolver = RoleEndpointResolver(catalog=catalog, environment="production", base_domain="minesweeper.online", ws_path="/mine-websocket")
    ep = resolver.resolve("chat")
    assert ep.ws_url == "wss://chat1.minesweeper.online/mine-websocket/?EIO=4&transport=websocket"
    node = catalog.get("lon2")
    assert node is not None
    assert node.ws_url.startswith("wss://")
    assert node.ping_url == "https://lon2.minesweeper.online/ping"


@pytest.mark.asyncio
async def test_global_http_authorize_not_routed_to_game_server(monkeypatch):
    calls = []

    class FakeHTTP:
        def __init__(self, base_url, user_agent, timeout=15.0):
            self.base_url = base_url

        async def authorize(self, session, session_token, device_id, fingerprint):
            calls.append(("authorize", self.base_url))
            return {
                "ticket": "t",
                "session": "s",
                "sessionId": 1,
                "userId": 12,
                "user": {"username": "u"},
                "ticketExpiresAt": 9999999999999,
            }

        async def ping(self, session, host=None):
            calls.append(("ping", host))
            return True

    monkeypatch.setattr("minesweeper_sdk.client.HttpBootstrapClient", FakeHTTP)
    cfg = ClientConfig(base_url="https://global.example", server_selection=ServerSelectionConfig(environment="production", base_domain="game.example"))
    async with MinesweeperClient(cfg) as client:
        await client.authorize()
        assert calls == [("authorize", "https://global.example")]


@pytest.mark.asyncio
async def test_probe_uses_node_ping_url_not_global_base_url(monkeypatch):
    seen = []

    class FakeResp:
        status = 200
        async def text(self): return "OK"
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    class FakeSession:
        def get(self, url, timeout=None):
            seen.append(url)
            return FakeResp()

    cfg = ClientConfig(base_url="https://global.example", server_selection=ServerSelectionConfig(environment="production", base_domain="game.example"))
    async with MinesweeperClient(cfg) as client:
        nodes = client.game_server_catalog.list_selectable()[:2]
        await client.server_selection_policy.probe_candidates(FakeSession(), nodes, stagger_seconds=0)
    assert seen
    assert all(u.startswith("https://") and "game.example/ping" in u for u in seen)
    assert all("global.example" not in u for u in seen)


@pytest.mark.asyncio
async def test_set_game_server_apply_failure_preserves_pending_2fa(monkeypatch):
    async def fake_probe(session, node, **kwargs):
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, True, "http_ping", (10.0,), 10.0, 10.0, 10.0, 0, 1)

    monkeypatch.setattr(ss, "probe_node", fake_probe)
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "tok"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.username = "u"
        client.auth.state.revoked = False
        client.auth._pending_2fa = TwoFactorChallenge.from_payload({
            "token": "secret", "purpose": "login", "stage": 1, "expiresAt": 9999999999999
        })

        async def boom(*args, **kwargs):
            raise RuntimeError("connect failed")

        monkeypatch.setattr(client, "connect_role", boom)
        with pytest.raises(RuntimeError):
            await client.set_game_server("lon2", apply=True)

        assert client.auth.get_pending_2fa_challenge() is not None
        assert client.auth.is_authenticated


@pytest.mark.asyncio
async def test_call_rpc_does_not_auto_failover_on_timeout(monkeypatch):
    from minesweeper_sdk.exceptions import RPCTimeoutError
    cfg = ClientConfig()
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "tok"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.revoked = False

        class DummyConn:
            node = "main3"
            transport = type("T", (), {"connected": True})()
            authorized = True

        monkeypatch.setattr(client.roles, "get_connection", lambda role: DummyConn() if role == "main" else None)
        async def boom(*args, **kwargs):
            raise RPCTimeoutError("timeout")
        monkeypatch.setattr(client.rpc, "call", boom)
        failover_called = {"n": 0}
        async def fail(*args, **kwargs):
            failover_called["n"] += 1
            return None
        monkeypatch.setattr(client, "failover_role", fail)

        with pytest.raises(RPCTimeoutError):
            await client.call_rpc("GetPlayersOnlineCountWS", None)
        assert failover_called["n"] == 0
