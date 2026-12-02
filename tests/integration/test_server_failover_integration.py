import asyncio
import json

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    ServerSelectionConfig,
)


async def _start_mock_node(*, node_id="chat1", drop_after_connect=None, drop_on_event=None, requests_out=None, delay_event=None, delay_seconds=0.0):
    app = web.Application()
    state = {"ws_connections": 0, "requests": requests_out if requests_out is not None else []}

    async def authorize(request):
        return web.json_response({
            "ticket": "t1",
            "session": "s1",
            "sessionId": 1,
            "ticketExpiresAt": 9999999999999,
            "userId": 12,
            "isNewUser": False,
        })

    async def ping(request):
        return web.Response(text="OK")

    async def ws_handler(request: web.Request):
        state["ws_connections"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":250,"pingTimeout":250,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw == "2":
                await ws.send_str("3")
            elif raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":1,"ticketExpiresAt":9999999999999}]')
                if drop_after_connect is not None and state["ws_connections"] >= drop_after_connect:
                    await ws.close()
                    return ws
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, payload, rid, _ver = ev[1]
                    state["requests"].append((node_id, ctrl, payload))
                    if drop_on_event == ctrl:
                        await ws.close()
                        return ws
                    if delay_event == ctrl and delay_seconds > 0:
                        await asyncio.sleep(delay_seconds)
                    await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True, "node": node_id, "ctrl": ctrl}]]]))
            elif raw.startswith("41"):
                await ws.close()
                break
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/ping", ping)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, state


def _patch_two_nodes(monkeypatch, client, port1, port2):
    from minesweeper_sdk.server_selection import ServerCandidate, ServerProbeResult
    import minesweeper_sdk.roles.connection as conn_mod
    import minesweeper_sdk.server_selection as ss_mod

    cand1 = ServerCandidate("chat1", f"127.0.0.1:{port1}", "chat", port1)
    cand2 = ServerCandidate("chat2", f"127.0.0.1:{port2}", "chat", port2)
    monkeypatch.setattr(client.server_selector, "candidates_for_role", lambda role: [cand1, cand2] if role == "chat" else [])

    real_build = conn_mod.RoleConnection._build_ws_url

    @staticmethod
    def fake_build_ws_url(node, base_url, ws_path):
        if node == "chat1":
            return f"ws://127.0.0.1:{port1}{ws_path}/?EIO=4&transport=websocket"
        if node == "chat2":
            return f"ws://127.0.0.1:{port2}{ws_path}/?EIO=4&transport=websocket"
        return real_build(node, base_url, ws_path)

    monkeypatch.setattr(conn_mod.RoleConnection, "_build_ws_url", fake_build_ws_url)

    async def fake_probe(session, candidate, *, samples, timeout, probe):
        if candidate.node_id == "chat1":
            return ServerProbeResult("chat1", candidate.hostname, "chat", False, (), None, None, 1, 0, "down")
        return ServerProbeResult("chat2", candidate.hostname, "chat", True, (10.0,), 10.0, 10.0, 0, 1)

    monkeypatch.setattr(ss_mod, "probe_candidate", fake_probe)


@pytest.mark.asyncio
async def test_auto_failover_not_triggered_for_identity_bound_main():
    runner, port, _ = await _start_mock_node(drop_after_connect=1)
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            request_timeout=0.3,
            connect_timeout=0.5,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.01, max_delay=0.02, max_attempts=1),
            server_selection=ServerSelectionConfig(mode="auto"),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        events = []
        async with MinesweeperClient(cfg) as client:
            client.on_event("server_selection_failover", lambda _n, p: events.append(p))
            await client.connect_role("main")
            await asyncio.sleep(0.5)
        assert any(e.get("role") == "main" and e.get("switched") is False for e in events)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_default_server_selection_preserves_behavior():
    cfg = ClientConfig()
    assert cfg.server_selection.mode == "auto"
    assert cfg.server_selection.max_failovers == 3
    client = MinesweeperClient(cfg)
    client.auth.state.user_id = 12
    assert client.roles.resolve_node_for_role("main") == "main3"
    await client.close()


@pytest.mark.asyncio
async def test_chat_failover_end_to_end_on_reconnect_exhaustion(monkeypatch):
    requests = []
    runner1, port1, _ = await _start_mock_node(node_id="chat1", drop_after_connect=1, requests_out=requests)
    runner2, port2, _ = await _start_mock_node(node_id="chat2", requests_out=requests)
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port1}",
            request_timeout=0.3,
            connect_timeout=0.5,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.01, max_delay=0.02, max_attempts=1),
            server_selection=ServerSelectionConfig(mode="auto", failure_threshold=1, cooldown_seconds=0),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        events = []
        async with MinesweeperClient(cfg) as client:
            client.on_event("server_selection_failover", lambda _n, p: events.append(p))
            await client.connect_role("chat", node="chat1")
            _patch_two_nodes(monkeypatch, client, port1, port2)
            for _ in range(60):
                await asyncio.sleep(0.05)
                c = client.roles.get_connection("chat")
                if c and c.node == "chat2" and c.transport.connected:
                    break
            conn2 = client.roles.get_connection("chat")
            assert conn2 is not None and conn2.node == "chat2"
            resp = await client.call_rpc("GetContactsWS", None)
            assert resp is not None
        assert any(e.get("switched") is True and e.get("to_node") == "chat2" for e in events)
        assert any(r[0] == "chat2" and r[1] == "GetContactsWS" for r in requests)
    finally:
        await runner1.cleanup()
        await runner2.cleanup()


@pytest.mark.asyncio
async def test_no_failover_when_pending_rpc(monkeypatch):
    runner1, port1, _ = await _start_mock_node(node_id="chat1")
    runner2, port2, _ = await _start_mock_node(node_id="chat2")
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port1}",
            server_selection=ServerSelectionConfig(mode="auto", failure_threshold=1, cooldown_seconds=0),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("chat", node="chat1")
            fut = client.rpc.tracker.register("chat1", 1000, "GetContactsWS")
            client.roles.server_selector.mark_failure("chat1")
            _patch_two_nodes(monkeypatch, client, port1, port2)
            result = await client.failover_role("chat")
            assert result.switched is False
            assert "pending RPCs" in result.reason
            fut.cancel()
            client.rpc.tracker.cancel("chat1", 1000)
    finally:
        await runner1.cleanup()
        await runner2.cleanup()


@pytest.mark.asyncio
async def test_no_resend_state_changing_rpc_after_timeout(monkeypatch):
    requests = []
    runner1, port1, _ = await _start_mock_node(node_id="chat1", delay_event="GetContactsWS", delay_seconds=0.5, requests_out=requests)
    runner2, port2, _ = await _start_mock_node(node_id="chat2", requests_out=requests)
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port1}",
            request_timeout=0.1,
            connect_timeout=0.5,
            server_selection=ServerSelectionConfig(mode="auto", failure_threshold=1, cooldown_seconds=0),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("chat", node="chat1")
            _patch_two_nodes(monkeypatch, client, port1, port2)
            with pytest.raises(Exception):
                await client.call_rpc("GetContactsWS", None, timeout=0.1)
            # Allow any accidental resend window
            await asyncio.sleep(0.2)
            # Failover may be possible now, but original timed-out request must not be resent.
            await client.failover_role("chat")
            await asyncio.sleep(0.1)
            chat1_requests = [r for r in requests if r[0] == "chat1" and r[1] == "GetContactsWS"]
            chat2_requests = [r for r in requests if r[0] == "chat2" and r[1] == "GetContactsWS"]
            assert len(chat1_requests) == 1
            assert len(chat2_requests) == 0
    finally:
        await runner1.cleanup()
        await runner2.cleanup()
