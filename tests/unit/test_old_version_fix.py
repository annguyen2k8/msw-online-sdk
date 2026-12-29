"""Regression tests for OldVersionEvent root cause, CLIENT_BUILD_VERSION=1069, and dynamic build sync."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    RPCResponseError,
    TwoFactorRequiredError,
)
from minesweeper_sdk.config import CLIENT_BUILD_VERSION
from minesweeper_sdk.transport.http import HttpBootstrapClient, parse_client_build_version

ROOT = Path(__file__).resolve().parents[2]


def test_default_client_build_version_is_1089() -> None:
    assert CLIENT_BUILD_VERSION == 1089
    cfg = ClientConfig()
    assert cfg.client_version == 1089
    assert cfg.auto_resolve_client_version is True


def test_parse_client_build_version_extracts_index_build() -> None:
    html = '<script src="/js/vendor-1069.js"></script><script defer src="/js/index-1069.js"></script>'
    assert parse_client_build_version(html) == 1069
    assert parse_client_build_version('<script src="/js/index-1072.js"></script>') == 1072
    assert parse_client_build_version("<html>no build</html>") is None
    assert parse_client_build_version('<script src="/js/index-0.js"></script>') is None


def test_parse_client_build_version_fallback_consistent_versioned_assets() -> None:
    html = """
    <html><head>
      <link rel="stylesheet" href="/css/styles-1070.css">
      <script src="/js/vendor-1070.js"></script>
      <script src="/js/en-1070.js"></script>
    </head></html>
    """
    assert parse_client_build_version(html) == 1070


def test_parse_client_build_version_rejects_conflicting_assets() -> None:
    html = '<script src="/js/vendor-1070.js"></script><link href="/css/styles-1069.css">'
    assert parse_client_build_version(html) is None


def test_parse_client_build_version_rejects_insufficient_single_asset_evidence() -> None:
    assert parse_client_build_version('<link rel="stylesheet" href="/css/styles-1070.css">') is None
    assert parse_client_build_version('<script src="/js/vendor-1070.js"></script>') is None


def test_parse_client_build_version_sdk_ua_variant_without_index_needs_consistent_evidence() -> None:
    # Observed live SDK-UA variant shape: only styles build marker, no index script.
    single_asset_variant = '<html><head><link rel="stylesheet" type="text/css" href="/css/styles-1070.css"></head></html>'
    assert parse_client_build_version(single_asset_variant) is None

    multi_asset_variant = """
    <html><head>
      <link rel="stylesheet" type="text/css" href="/css/styles-1070.css">
    </head><body>
      <script src="/js/vendor-1070.js"></script>
      <script src="/js/en-1070.js"></script>
    </body></html>
    """
    assert parse_client_build_version(multi_asset_variant) == 1070


@pytest.mark.asyncio
async def test_signin_old_version_1064_rejected_and_1069_accepted() -> None:
    """Reproduce exact OldVersionEvent on 1064 and verify 1069 succeeds on SignInWS -> 2FA."""
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    seen_versions: list[int] = []

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_ver",
                "sessionId": 10,
                "ticket": "t_ver",
                "ticketExpiresAt": future_exp,
                "userId": 11,
                "user": {"id": 11, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":10,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    seen_versions.append(ver)
                    if ctrl == "SignInWS":
                        if ver < 1069:
                            await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                        else:
                            resp = {
                                "auth": {
                                    "purpose": "login",
                                    "token": "tok_ok",
                                    "email": "u***@example.com",
                                    "stage": 1,
                                    "expiresAt": future_exp,
                                }
                            }
                            await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [resp]]]))
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        # 1. Explicit outdated build 1064 reproduces OldVersionEvent immediately (no timeout)
        cfg_old = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            client_version=1064,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="ver0001"),
        )
        async with MinesweeperClient(cfg_old) as client_old:
            with pytest.raises(RPCResponseError) as exc_info:
                await client_old.auth.login("user", "pw", timeout=2.0)
            assert exc_info.value.handler_name == "OldVersionEvent"
            assert exc_info.value.controller == "SignInWS"
            assert "outdated" in str(exc_info.value)

        # 2. Default build 1069 succeeds and advances to 2FA challenge
        cfg_new = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="ver0002"),
        )
        async with MinesweeperClient(cfg_new) as client_new:
            with pytest.raises(TwoFactorRequiredError):
                await client_new.auth.login("user", "pw", timeout=2.0)
            assert seen_versions == [1064, CLIENT_BUILD_VERSION]
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_syncs_from_public_html_and_respects_overrides() -> None:
    app = web.Application()
    html_calls = 0

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        return web.Response(
            text='<html><script src="/js/index-1071.js"></script></html>',
            content_type="text/html",
        )

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_dyn",
                "sessionId": 1,
                "ticket": "t_dyn",
                "ticketExpiresAt": 9999999999000,
                "userId": 20,
                "user": {"id": 20, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":1,"ticketExpiresAt":9999999999000}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    _ctrl, _params, rid, ver = ev[1]
                    await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ver": ver}]]]))
        return ws

    app.router.add_get("/", homepage)
    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        # 1. force=True resolves 1071 from public homepage and propagates to RPCs
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="dyn0001"),
        )
        async with MinesweeperClient(cfg) as client:
            resolved = await client.refresh_client_version(force=True)
            assert resolved == 1071
            assert client.capabilities.client_version == 1071
            await client.authorize()
            resp = await client.call_rpc("GetRanksTableWS", None)
            assert resp is not None
            assert resp.payload == {"ver": 1071}
            # Cached on subsequent calls
            assert await client.refresh_client_version() == 1071
            assert html_calls == 1

        # 2. Explicit client_version override is never overwritten
        cfg_pin = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            client_version=1065,
            rate_limit_interval=0.0,
        )
        async with MinesweeperClient(cfg_pin) as client_pin:
            assert await client_pin.refresh_client_version(force=True) == 1065
            assert client_pin.rpc.client_version == 1065
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_falls_back_safely_on_http_failure() -> None:
    app = web.Application()

    async def homepage_503(_req: web.Request) -> web.Response:
        return web.Response(status=503, text="unavailable")

    app.router.add_get("/", homepage_503)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            ver = await client.refresh_client_version(force=True)
            assert ver == CLIENT_BUILD_VERSION == 1089
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_discovers_new_build_after_homepage_transition() -> None:
    app = web.Application()
    html_calls = 0

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        build = 1069 if html_calls == 1 else 1072
        return web.Response(
            text=f'<html><script src="/js/index-{build}.js"></script><link href="/css/app-{build}.css"></html>',
            content_type="text/html",
        )

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            assert await client.refresh_client_version(force=True) == 1069
            assert await client.refresh_client_version(force=True) == 1072
            assert client.capabilities.client_version == 1072
            assert client.discovered_client_version == 1072
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_rejects_inconsistent_or_malformed_assets() -> None:
    app = web.Application()
    mode = {"html": '<script src="/js/index-1072.js"></script><script src="/js/vendor-1071.js"></script>'}

    async def homepage(_req: web.Request) -> web.Response:
        return web.Response(text=mode["html"], content_type="text/html")

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            assert await client.refresh_client_version(force=True) == CLIENT_BUILD_VERSION
            mode["html"] = '<script src="/js/index-.js"></script>'
            client._client_version_synced = False  # type: ignore[attr-defined]
            assert await client.refresh_client_version(force=True) == CLIENT_BUILD_VERSION
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_singleflight_for_concurrent_calls() -> None:
    app = web.Application()
    html_calls = 0

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        await asyncio.sleep(0.05)
        return web.Response(text='<script src="/js/index-1073.js"></script>', content_type="text/html")

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            results = await asyncio.gather(*(client.refresh_client_version(force=True) for _ in range(5)))
            assert results == [1073, 1073, 1073, 1073, 1073]
            assert html_calls == 1
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_uses_consistent_non_index_assets_when_index_missing() -> None:
    app = web.Application()

    async def homepage(_req: web.Request) -> web.Response:
        # Simulates SDK-UA-like variant: no index-*.js, but consistent versioned assets.
        return web.Response(
            text=(
                '<html><head><link rel="stylesheet" href="/css/styles-1070.css"></head>'
                '<body><script src="/js/vendor-1070.js"></script><script src="/js/en-1070.js"></script></body></html>'
            ),
            content_type="text/html",
        )

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            assert await client.refresh_client_version(force=True) == 1070
            assert client.active_client_version == 1070
            assert client.discovered_client_version == 1070
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_refresh_client_version_ignores_single_non_index_asset() -> None:
    app = web.Application()

    async def homepage(_req: web.Request) -> web.Response:
        return web.Response(
            text='<html><head><link rel="stylesheet" href="/css/styles-1070.css"></head></html>',
            content_type="text/html",
        )

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(base_url=f"http://127.0.0.1:{port}", protocol_root=ROOT)
        async with MinesweeperClient(cfg) as client:
            assert await client.refresh_client_version(force=True) == CLIENT_BUILD_VERSION
            assert client.active_client_version == CLIENT_BUILD_VERSION
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_signin_old_version_refresh_discovers_new_build_without_index_and_requires_explicit_retry() -> None:
    app = web.Application()
    html_calls = 0
    signin_versions: list[int] = []
    future_exp = int((time.time() + 300) * 1000)

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        # New build discoverable only via consistent non-index assets.
        return web.Response(
            text=(
                '<html><head><link rel="stylesheet" href="/css/styles-1070.css"></head>'
                '<body><script src="/js/vendor-1070.js"></script><script src="/js/en-1070.js"></script></body></html>'
            ),
            content_type="text/html",
        )

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_noidx",
                "sessionId": 1,
                "ticket": "t_noidx",
                "ticketExpiresAt": future_exp,
                "userId": 1,
                "user": {"id": 1, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":1,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    if ctrl == "SignInWS":
                        signin_versions.append(ver)
                        await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                    else:
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True, "ver": ver}]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="noidx01"),
        )
        async with MinesweeperClient(cfg) as client:
            changed_events: list[dict[str, Any]] = []
            client.on_event("client_version_changed", lambda _n, p: changed_events.append(p if isinstance(p, dict) else {"p": p}))
            with pytest.raises(RPCResponseError) as exc_info:
                await client.auth.login("user", "pw", timeout=2.0)

            err = exc_info.value
            assert err.handler_name == "OldVersionEvent"
            assert "explicitly retry" in str(err)
            assert signin_versions == [CLIENT_BUILD_VERSION]  # no automatic SignInWS retry
            assert client.active_client_version == 1070
            assert client.discovered_client_version == 1070
            assert html_calls == 1
            assert client.rpc.tracker.pending_count == 0
            assert any(e.get("active_version") == 1070 for e in changed_events)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_old_version_event_triggers_single_refresh_and_no_auth_retry() -> None:
    app = web.Application()
    html_calls = 0
    signin_versions: list[int] = []

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        build = 1074 if html_calls >= 1 else 1069
        return web.Response(text=f'<script src="/js/index-{build}.js"></script>', content_type="text/html")

    future_exp = int((time.time() + 300) * 1000)

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_ov",
                "sessionId": 1,
                "ticket": "t_ov",
                "ticketExpiresAt": future_exp,
                "userId": 1,
                "user": {"id": 1, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":1,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    if ctrl == "SignInWS":
                        signin_versions.append(ver)
                        await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                    else:
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True, "ver": ver}]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="ov00001"),
        )
        async with MinesweeperClient(cfg) as client:
            changed_events: list[dict[str, Any]] = []
            client.on_event("client_version_changed", lambda _n, p: changed_events.append(p if isinstance(p, dict) else {"p": p}))
            with pytest.raises(RPCResponseError) as exc_info:
                await client.auth.login("user", "pw", timeout=2.0)
            err = exc_info.value
            assert err.handler_name == "OldVersionEvent"
            assert "explicitly retry" in str(err)
            assert signin_versions == [CLIENT_BUILD_VERSION]  # no automatic SignInWS retry
            assert client.active_client_version == 1074
            assert html_calls == 1
            assert len(changed_events) >= 1
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_old_version_event_refresh_failure_preserves_original_error() -> None:
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)

    async def homepage(_req: web.Request) -> web.Response:
        return web.Response(status=503, text="unavailable")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_ovf",
                "sessionId": 1,
                "ticket": "t_ovf",
                "ticketExpiresAt": future_exp,
                "userId": 2,
                "user": {"id": 2, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":1,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    _ctrl, _params, rid, _ver = ev[1]
                    await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="ovf0001"),
        )
        async with MinesweeperClient(cfg) as client:
            with pytest.raises(RPCResponseError) as exc_info:
                await client.auth.login("user", "pw", timeout=2.0)
            assert exc_info.value.handler_name == "OldVersionEvent"
            assert "did not detect a newer version" in str(exc_info.value)
            assert client.active_client_version == CLIENT_BUILD_VERSION
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_custom_client_version_not_overwritten_by_old_version_recovery() -> None:
    app = web.Application()
    html_calls = 0
    future_exp = int((time.time() + 300) * 1000)

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        return web.Response(text='<script src="/js/index-1099.js"></script>', content_type="text/html")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_pin",
                "sessionId": 3,
                "ticket": "t_pin",
                "ticketExpiresAt": future_exp,
                "userId": 3,
                "user": {"id": 3, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":3,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    _ctrl, _params, rid, ver = ev[1]
                    await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", [ver]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            client_version=1065,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="pin0001"),
        )
        async with MinesweeperClient(cfg) as client:
            with pytest.raises(RPCResponseError) as exc_info:
                await client.auth.login("user", "pw", timeout=2.0)
            assert exc_info.value.handler_name == "OldVersionEvent"
            assert client.configured_client_version == 1065
            assert client.active_client_version == 1065
            assert html_calls == 0
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_fetch_client_build_version_retries_with_fallback_ua_on_ambiguous_200() -> None:
    app = web.Application()
    seen_uas: list[str] = []

    async def homepage(req: web.Request) -> web.Response:
        ua = req.headers.get("User-Agent", "")
        seen_uas.append(ua)
        # Simulate UA-filtered shell page: 200 but only a single style asset.
        if "Python 3.14; aiohttp" in ua:
            return web.Response(
                text='<html><head><link rel="stylesheet" href="/css/styles-1071.css"></head></html>',
                content_type="text/html",
            )
        return web.Response(
            text=(
                '<html><head><link rel="stylesheet" href="/css/styles-1071.css"></head>'
                '<body><script src="/js/vendor-1071.js"></script><script src="/js/en-1071.js"></script>'
                '<script src="/js/index-1071.js"></script></body></html>'
            ),
            content_type="text/html",
        )

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        import aiohttp

        http = HttpBootstrapClient(f"http://127.0.0.1:{port}", "minesweeper-sdk/0.10.0 (Python 3.14; aiohttp)")
        async with aiohttp.ClientSession() as session:
            build = await http.fetch_client_build_version(session)
        assert build == 1071
        assert len(seen_uas) == 2
        assert "Python 3.14; aiohttp" in seen_uas[0]
        assert seen_uas[1] != seen_uas[0]
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_fetch_client_build_version_does_not_retry_fallback_when_primary_fails_http() -> None:
    app = web.Application()
    calls = 0

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal calls
        calls += 1
        return web.Response(status=503, text="unavailable")

    app.router.add_get("/", homepage)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        import aiohttp

        http = HttpBootstrapClient(f"http://127.0.0.1:{port}", "minesweeper-sdk/0.10.0 (Python 3.14; aiohttp)")
        async with aiohttp.ClientSession() as session:
            build = await http.fetch_client_build_version(session)
        assert build is None
        assert calls == 1
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_multiple_roles_use_same_resolved_version_after_refresh() -> None:
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    seen_role_versions: dict[str, list[int]] = {"main": [], "chat": []}

    async def homepage(_req: web.Request) -> web.Response:
        return web.Response(text='<script src="/js/index-1075.js"></script>', content_type="text/html")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_roles",
                "sessionId": 10,
                "ticket": "t_roles",
                "ticketExpiresAt": future_exp,
                "userId": 10,
                "user": {"id": 10, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":10,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    role = "chat" if ctrl == "GetContactsWS" else "main"
                    seen_role_versions.setdefault(role, []).append(ver)
                    await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True}]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="roles01"),
            allow_unsafe_controllers=True,
        )
        async with MinesweeperClient(cfg) as client:
            assert await client.refresh_client_version(force=True) == 1075
            await client.authorize()
            await client.connect_role("main")
            await client.connect_role("chat")
            await client.call_rpc("GetRanksTableWS", None)
            await client.call_rpc("GetContactsWS", None)
            assert seen_role_versions["main"] == [1075]
            assert seen_role_versions["chat"] == [1075]
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_old_version_recovery_does_not_cause_rpc_correlation_regression() -> None:
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    html_calls = 0

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        build = CLIENT_BUILD_VERSION + 7 if html_calls >= 1 else CLIENT_BUILD_VERSION
        return web.Response(text=f'<script src="/js/index-{build}.js"></script>', content_type="text/html")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_corr",
                "sessionId": 11,
                "ticket": "t_corr",
                "ticketExpiresAt": future_exp,
                "userId": 11,
                "user": {"id": 11, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":11,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    if ctrl == "GetRanksTableWS" and ver < CLIENT_BUILD_VERSION + 7:
                        await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                    else:
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ctrl": ctrl, "ver": ver}]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="corr001"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.authorize()
            await client.connect_role("main")
            reqs = [client.call_rpc("GetRanksTableWS", None), client.call_rpc("GetUserDetailDataWS", {"popupRandId": None, "userId": 11})]
            results = await asyncio.gather(*reqs, return_exceptions=True)
            assert isinstance(results[0], RPCResponseError)
            assert results[0].handler_name == "OldVersionEvent"
            assert not isinstance(results[1], Exception)
            assert results[1].payload["ctrl"] == "GetUserDetailDataWS"
            assert client.rpc.tracker.pending_count == 0
            retry = await client.call_rpc("GetRanksTableWS", None)
            assert retry is not None
            assert retry.payload["ver"] == CLIENT_BUILD_VERSION + 7
    finally:
        await runner.cleanup()

@pytest.mark.asyncio
async def test_concurrent_old_version_events_share_single_discovery() -> None:
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    html_calls = 0
    seen_versions: dict[str, list[int]] = {"GetRanksTableWS": [], "GetUserDetailDataWS": []}

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        await asyncio.sleep(0.05)
        return web.Response(text=f'<script src="/js/index-{CLIENT_BUILD_VERSION + 8}.js"></script>', content_type="text/html")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_cov",
                "sessionId": 12,
                "ticket": "t_cov",
                "ticketExpiresAt": future_exp,
                "userId": 12,
                "user": {"id": 12, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":12,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    seen_versions.setdefault(ctrl, []).append(ver)
                    if ctrl in ("GetRanksTableWS", "GetUserDetailDataWS") and ver < CLIENT_BUILD_VERSION + 8:
                        await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                    else:
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ctrl": ctrl, "ver": ver}]]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="cov0001"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.authorize()
            await client.connect_role("main")
            results = await asyncio.gather(
                client.call_rpc("GetRanksTableWS", None),
                client.call_rpc("GetUserDetailDataWS", {"popupRandId": None, "userId": 12}),
                return_exceptions=True,
            )
            assert len(results) == 2
            for res in results:
                assert isinstance(res, RPCResponseError)
                assert res.handler_name == "OldVersionEvent"
                assert "explicitly retry" in str(res)
            assert html_calls == 1
            assert seen_versions["GetRanksTableWS"] == [CLIENT_BUILD_VERSION]
            assert seen_versions["GetUserDetailDataWS"] == [CLIENT_BUILD_VERSION]
            assert client.active_client_version == CLIENT_BUILD_VERSION + 8
            assert client.discovered_client_version == CLIENT_BUILD_VERSION + 8
            assert client.configured_client_version == CLIENT_BUILD_VERSION
            assert client.rpc.tracker.pending_count == 0
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_concurrent_old_version_events_failed_discovery_preserves_state() -> None:
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    html_calls = 0
    seen_versions: dict[str, list[int]] = {"GetRanksTableWS": [], "GetUserDetailDataWS": []}

    async def homepage(_req: web.Request) -> web.Response:
        nonlocal html_calls
        html_calls += 1
        await asyncio.sleep(0.05)
        return web.Response(status=503, text="unavailable")

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_cov2",
                "sessionId": 13,
                "ticket": "t_cov2",
                "ticketExpiresAt": future_exp,
                "userId": 13,
                "user": {"id": 13, "username": None},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":13,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _params, rid, ver = ev[1]
                    seen_versions.setdefault(ctrl, []).append(ver)
                    await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
        return ws

    app.router.add_get("/", homepage)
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
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="cov0002"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.authorize()
            await client.connect_role("main")
            results = await asyncio.gather(
                client.call_rpc("GetRanksTableWS", None),
                client.call_rpc("GetUserDetailDataWS", {"popupRandId": None, "userId": 13}),
                return_exceptions=True,
            )
            assert len(results) == 2
            for res in results:
                assert isinstance(res, RPCResponseError)
                assert res.handler_name == "OldVersionEvent"
                assert "did not detect a newer version" in str(res)
            assert html_calls == 1
            assert seen_versions["GetRanksTableWS"] == [CLIENT_BUILD_VERSION]
            assert seen_versions["GetUserDetailDataWS"] == [CLIENT_BUILD_VERSION]
            assert client.active_client_version == CLIENT_BUILD_VERSION
            assert client.discovered_client_version is None
            assert client.configured_client_version == CLIENT_BUILD_VERSION
            assert client.rpc.tracker.pending_count == 0
    finally:
        await runner.cleanup()
