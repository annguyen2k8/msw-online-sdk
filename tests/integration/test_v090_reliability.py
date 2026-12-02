"""Deterministic reliability, overflow, concurrency, cancellation, and stress tests for v0.9.0."""

import asyncio
from contextlib import aclosing

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    ClientDiagnostics,
    ConnectionClosedError,
    MinesweeperClient,
    ReconnectConfig,
    StreamOverflowError,
)
from minesweeper_sdk.events import EventDispatcher


@pytest.mark.asyncio
async def test_v090_concurrent_connect_role_serialized_no_leak() -> None:
    """Concurrent connect_role('main') calls must share one RoleConnection without leaking sockets."""
    ws_connections = 0
    app = web.Application()

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response({
            "session": "s",
            "sessionId": 1,
            "ticket": "t",
            "ticketExpiresAt": 9999999999000,
            "userId": 42,
        })

    async def ws_handler(req: web.Request) -> web.WebSocketResponse:
        nonlocal ws_connections
        ws_connections += 1
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type == WSMsgType.TEXT and msg.data.startswith("40"):
                await asyncio.sleep(0.02)
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":1,"ticketExpiresAt":9999999999999}]')
            elif msg.type == WSMsgType.TEXT and msg.data.startswith("41"):
                await ws.close()
                break
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="rel0001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await asyncio.gather(
                client.connect_role("main"),
                client.connect_role("main"),
                client.connect_role("main"),
            )
            assert ws_connections == 1
            diag = client.diagnostics
            assert isinstance(diag, ClientDiagnostics)
            assert diag.active_roles == ["main"]
            assert diag.pending_rpc_count == 0
            assert "t2" not in repr(diag)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_v090_event_stream_overflow_policies_and_idempotent_unsubscribe() -> None:
    client = MinesweeperClient()
    overflow_notices: list[tuple[str, int]] = []
    disp = EventDispatcher(
        client.events_registry,
        on_overflow=lambda name, count: overflow_notices.append((name, count)),
    )

    # 1) drop_oldest
    async with aclosing(disp.stream(max_queue=2, overflow_policy="drop_oldest")) as events:
        await disp.dispatch("ContactsEvent", [{"n": 1}])
        await disp.dispatch("ContactsEvent", [{"n": 2}])
        await disp.dispatch("ContactsEvent", [{"n": 3}])
        assert disp.overflow_count == 1
        assert disp.dropped_count == 1
        assert len(overflow_notices) == 1
        first = await events.__anext__()
        second = await events.__anext__()
        assert first.payload == [{"n": 2}]
        assert second.payload == [{"n": 3}]

    # 2) drop_newest
    async with aclosing(disp.stream(max_queue=1, overflow_policy="drop_newest")) as events:
        await disp.dispatch("ContactsEvent", [{"n": 10}])
        await disp.dispatch("ContactsEvent", [{"n": 20}])
        only = await events.__anext__()
        assert only.payload == [{"n": 10}]
        assert disp.dropped_count == 2

    # 3) raise -> StreamOverflowError
    async with aclosing(disp.stream(max_queue=1, overflow_policy="raise")) as events:
        await disp.dispatch("ContactsEvent", [{"n": 1}])
        await disp.dispatch("ContactsEvent", [{"n": 2}])
        with pytest.raises(StreamOverflowError):
            await events.__anext__()

    # 4) Idempotent unsubscribe
    unsub = disp.subscribe("ContactsEvent", lambda _n, _p: None)
    assert disp.subscriber_count == 1
    unsub()
    unsub()
    assert disp.subscriber_count == 0
    await client.close()


@pytest.mark.asyncio
async def test_v090_repeated_client_lifecycle_and_pending_rpc_cleanup() -> None:
    for _ in range(5):
        client = MinesweeperClient()
        fut = client.rpc.tracker.register("main1", 1001, "GetPlayersOnlineCountWS")
        # Late/duplicate resolve returns False for unknown IDs
        assert client.rpc.tracker.resolve("main1", 9999, "ApiEvent", {}) is False
        assert client.diagnostics.pending_rpc_count == 1
        await client.close()
        assert fut.done()
        with pytest.raises(ConnectionClosedError):
            fut.result()
        assert client.diagnostics.pending_rpc_count == 0
        assert client.diagnostics.event_subscriber_count == 0


@pytest.mark.asyncio
async def test_v090_bounded_stress_events_and_cache_observability() -> None:
    client = MinesweeperClient(ClientConfig(profile_cache_ttl=60.0))
    received = 0

    async def consumer() -> None:
        nonlocal received
        async with aclosing(client.events.stream(max_queue=64, overflow_policy="drop_oldest")) as events:
            async for _ev in events:
                received += 1
                if received >= 100:
                    break

    task = asyncio.create_task(consumer())
    await asyncio.sleep(0.01)
    for i in range(100):
        await client.events.dispatch("QuestCompletedEvent", {"seq": i})
        if i % 20 == 19:
            await asyncio.sleep(0)
    await asyncio.wait_for(task, timeout=2.0)

    diag = client.diagnostics
    assert diag.events_dispatched == 100
    assert diag.event_subscriber_count == 0
    assert diag.to_dict()["events_dispatched"] == 100
    await client.close()
