"""Hardening tests: concurrency, out-of-order correlation, heartbeat timeout, safety classes, and cleanup."""

import asyncio
import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    AuthorizedWaitTimeoutError,
    ClientConfig,
    ConnectionClosedError,
    MinesweeperClient,
    ProtocolError,
    ReconnectConfig,
    SafetyClass,
    SessionExpiredError,
    UnsafeControllerError,
    ValidationError,
)
from minesweeper_sdk.rpc.correlation import PendingRequestTracker, RequestIdAllocator

ROOT = Path(__file__).resolve().parents[2]


async def _start_hardening_server(mode: str = "out_of_order"):
    app = web.Application()
    state = {"connections": 0, "received_rids": [], "send_times": []}

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "mock_sess",
            "sessionId": 100,
            "ticket": "mock_tkt",
            "ticketExpiresAt": 9999999999000,
            "userId": 15,
            "isNewUser": False,
        })

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state["connections"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        if mode == "heartbeat_timeout":
            await ws.send_str('0{"sid":"hb","upgrades":[],"pingInterval":40,"pingTimeout":40,"maxPayload":1000000}')
        else:
            await ws.send_str('0{"sid":"ok","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')

        pending_out_of_order = []

        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                if mode == "session_closed":
                    await ws.send_str('44{"message":"err","data":{"code":"SESSION_CLOSED"}}')
                    await ws.close()
                    break
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"mock_tkt2","sessionId":100,"ticketExpiresAt":9999999999999}]')
                if mode == "heartbeat_timeout":
                    # Stop sending anything so client hits heartbeat timeout
                    continue
            elif raw.startswith("41"):
                await ws.close()
                break
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, req_obj, rid, _ = ev[1]
                    state["received_rids"].append(rid)
                    state["send_times"].append(asyncio.get_running_loop().time())
                    if mode == "drop_with_pending":
                        await ws.close()
                        break
                    if mode == "out_of_order":
                        pending_out_of_order.append((ctrl, rid))
                        if len(pending_out_of_order) == 5:
                            # Reply in reverse order + one duplicate + one unknown req_id
                            for c, r in reversed(pending_out_of_order):
                                await ws.send_str("42" + json.dumps(["response", [r, "ApiEvent", [{"rid": r, "ctrl": c}]]]))
                            await ws.send_str("42" + json.dumps(["response", [pending_out_of_order[0][1], "ApiEvent", [{"dup": True}]]]))
                            await ws.send_str("42" + json.dumps(["response", [99999, "ApiEvent", [{"unknown": True}]]]))
                            pending_out_of_order.clear()

        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, state


@pytest.mark.asyncio
async def test_concurrent_out_of_order_and_rate_limit_serialization():
    runner, port, state = await _start_hardening_server("out_of_order")
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.03,
            request_timeout=2.0,
            auth=AuthConfig(device_id="hard001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("main")
            tasks = [asyncio.create_task(client.call_rpc("GetRanksTableWS", None)) for _ in range(5)]
            results = await asyncio.gather(*tasks)
            returned_rids = [r.payload["rid"] for r in results if r is not None]
            assert len(set(returned_rids)) == 5
            assert client.rpc.tracker.pending_count == 0
            # Verify rate limiter serialized the 5 calls (~0.03s apart)
            deltas = [state["send_times"][i + 1] - state["send_times"][i] for i in range(4)]
            assert all(d >= 0.02 for d in deltas)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_cancellation_and_disconnect_cleanup():
    runner, port, _ = await _start_hardening_server("drop_with_pending")
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="hard002", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("main")
            with pytest.raises(ConnectionClosedError):
                await client.call_rpc("GetRanksTableWS", None)
            assert client.rpc.tracker.pending_count == 0
            assert client.connection_status.roles["main"].authorized is False
        # Idempotent close
        await client.close()
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_heartbeat_timeout_triggers_reconnect():
    runner, port, state = await _start_hardening_server("heartbeat_timeout")
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.02, max_delay=0.05, max_attempts=2),
            auth=AuthConfig(device_id="hard003", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("main")
            for _ in range(12):
                if state["connections"] >= 2:
                    break
                await asyncio.sleep(0.05)
            assert state["connections"] >= 2
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_session_closed_stops_reconnect():
    runner, port, state = await _start_hardening_server("session_closed")
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            connect_timeout=0.3,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.02, max_delay=0.05, max_attempts=3),
            auth=AuthConfig(device_id="hard004", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            with pytest.raises(AuthorizedWaitTimeoutError) as exc_info:
                await client.connect_role("main")
            assert isinstance(exc_info.value.__cause__, asyncio.TimeoutError)
            assert state["connections"] == 1
    finally:
        await runner.cleanup()


def test_request_id_collision_prevention():
    alloc = RequestIdAllocator(start=1000, maximum=1001)
    tracker = PendingRequestTracker()
    loop = asyncio.new_event_loop()
    try:
        async def run():
            rid1, _ = tracker.allocate_and_register(alloc, "main1", "A")
            rid2, _ = tracker.allocate_and_register(alloc, "main1", "B")
            assert {rid1, rid2} == {1000, 1001}
            with pytest.raises(ProtocolError):
                tracker.allocate_and_register(alloc, "main1", "C")
            tracker.fail_all()

        loop.run_until_complete(run())
    finally:
        loop.close()


def test_safety_classification_and_payload_limits():
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT, max_payload_bytes=32))
    assert client.get_controller("GetRanksTableWS").safety_class == SafetyClass.PUBLIC_READ_ONLY
    assert client.get_controller("CheckActiveArenaWS").safety_class == SafetyClass.SESSION_SCOPED
    assert client.get_controller("BuyStoreSlotWS").safety_class == SafetyClass.STATE_CHANGING
    assert client.get_controller("UpdateProfileWS").safety_class == SafetyClass.SENSITIVE
    assert client.get_controller("AdminGetDataWS").safety_class == SafetyClass.ADMINISTRATIVE

    # State-changing blocked by default
    with pytest.raises(UnsafeControllerError):
        client.rpc._check_safety("BuyStoreSlotWS", SafetyClass.STATE_CHANGING)

    # Large payload rejected
    search_meta = client.get_controller("SearchUserWS")
    with pytest.raises(ValidationError):
        client.validator.validate_request(search_meta, {"query": "x" * 100, "isFinal": True})
