#!/usr/bin/env python3
"""Authorized, non-destructive runtime WebSocket capture for minesweeper.online via aiohttp."""

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
import aiohttp

ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "evidence" / "LIVE_VERIFIED" / "raw_capture_redacted.json"
CLIENT_VERSION = 1064

SENSITIVE_KEYS = {"session", "sessionId", "ticket", "sid", "geolocation", "ip", "email", "token", "userId"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def redact_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in SENSITIVE_KEYS and v is not None:
                out[k] = "<REDACTED>"
            else:
                out[k] = redact_obj(v)
        return out
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    return obj


def redact_raw_frame(raw: str) -> str:
    # Redact JSON fields inside Engine.IO/Socket.IO text frames while preserving structure
    for key in ("ticket", "session", "sessionId", "sid"):
        raw = re.sub(
            rf'("{key}"\s*:\s*")([^"]+)(")',
            r'\1<REDACTED>\3',
            raw,
        )
    return raw


def parse_eio_sio(raw: str) -> dict:
    if not raw:
        return {"eio_type": None, "sio_type": None, "parsed": None}
    eio_code = raw[0]
    eio_map = {"0": "OPEN", "1": "CLOSE", "2": "PING", "3": "PONG", "4": "MESSAGE", "5": "UPGRADE", "6": "NOOP"}
    eio_type = eio_map.get(eio_code, f"UNKNOWN({eio_code})")
    sio_type = None
    ack_id = None
    parsed = None
    rest = raw[1:]
    if eio_code == "0":
        try:
            parsed = json.loads(rest)
        except Exception:
            parsed = rest
    elif eio_code == "4" and rest:
        sio_code = rest[0]
        sio_map = {"0": "CONNECT", "1": "DISCONNECT", "2": "EVENT", "3": "ACK", "4": "CONNECT_ERROR", "5": "BINARY_EVENT", "6": "BINARY_ACK"}
        sio_type = sio_map.get(sio_code, f"UNKNOWN({sio_code})")
        body = rest[1:]
        m = re.match(r"^(\d+)(.*)$", body, re.S)
        if m and sio_code in ("2", "3"):
            ack_id = int(m.group(1))
            body = m.group(2)
        if body:
            try:
                parsed = json.loads(body)
            except Exception:
                parsed = body
    return {
        "eio_type": eio_type,
        "sio_type": sio_type,
        "ack_id": ack_id,
        "parsed": redact_obj(parsed),
    }


async def capture_node(
    session: aiohttp.ClientSession,
    node: str,
    role: str,
    ticket: str,
    sess_token: str,
    rpcs: list[tuple[str, object]] | None = None,
    send_ping_probe: bool = False,
    test_reconnect: bool = False,
) -> dict:
    url = f"wss://{node}.minesweeper.online/mine-websocket/?EIO=4&transport=websocket"
    frames = []
    req_counter = 1000
    authorized_ok = False

    def record(direction: str, frame_type: str, raw: str):
        meta = parse_eio_sio(raw) if frame_type == "TEXT" else {"eio_type": "BINARY", "sio_type": None, "ack_id": None, "parsed": f"<binary len={len(raw)}>"}
        frames.append({
            "timestamp": now_iso(),
            "node": node,
            "role": role,
            "direction": direction,
            "frame_type": frame_type,
            "eio_type": meta["eio_type"],
            "sio_type": meta["sio_type"],
            "ack_id": meta["ack_id"],
            "parsed": meta["parsed"],
            "raw_redacted": redact_raw_frame(raw) if frame_type == "TEXT" else raw,
        })

    async def run_once(phase: str):
        nonlocal req_counter, authorized_ok
        async with session.ws_connect(url, origin="https://minesweeper.online", timeout=15) as ws:
            # 1. Expect Engine.IO OPEN ("0{...}")
            msg = await ws.receive(timeout=10)
            if msg.type == aiohttp.WSMsgType.TEXT:
                record("S->C", "TEXT", msg.data)

            # 2. Send Socket.IO CONNECT with auth payload ("40{...}")
            connect_pkt = "40" + json.dumps({"ticket": ticket, "session": sess_token})
            await ws.send_str(connect_pkt)
            record("C->S", "TEXT", connect_pkt)

            # 3. Read CONNECT ACK ("40{...}") and "authorized" event ("42[...]")
            for _ in range(5):
                try:
                    msg = await ws.receive(timeout=5)
                except asyncio.TimeoutError:
                    break
                if msg.type == aiohttp.WSMsgType.TEXT:
                    record("S->C", "TEXT", msg.data)
                    if msg.data == "2":
                        await ws.send_str("3")
                        record("C->S", "TEXT", "3")
                    elif '"authorized"' in msg.data:
                        authorized_ok = True
                        break
                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    break

            if phase == "primary" and authorized_ok:
                # 4. Optional application ping "p" with ack id 0 -> 420["p"]
                if send_ping_probe:
                    pkt = '420["p"]'
                    await ws.send_str(pkt)
                    record("C->S", "TEXT", pkt)
                    try:
                        msg = await ws.receive(timeout=3)
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            record("S->C", "TEXT", msg.data)
                            if msg.data == "2":
                                await ws.send_str("3")
                                record("C->S", "TEXT", "3")
                    except asyncio.TimeoutError:
                        pass

                # 5. Send read-only public RPCs sequentially with polite 250ms spacing
                if rpcs:
                    for ctrl, req_body in rpcs:
                        req_counter += 1
                        rid = req_counter
                        pkt = "42" + json.dumps(["request", [ctrl, req_body, rid, CLIENT_VERSION]])
                        await ws.send_str(pkt)
                        record("C->S", "TEXT", pkt)
                        # Wait briefly for matching response or heartbeat
                        deadline = asyncio.get_event_loop().time() + 3.0
                        while asyncio.get_event_loop().time() < deadline:
                            try:
                                msg = await ws.receive(timeout=1.5)
                            except asyncio.TimeoutError:
                                break
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                record("S->C", "TEXT", msg.data)
                                if msg.data == "2":
                                    await ws.send_str("3")
                                    record("C->S", "TEXT", "3")
                                elif msg.data.startswith("42") and f"[{rid}," in msg.data:
                                    break
                            elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                break
                        await asyncio.sleep(0.25)

            # Graceful Socket.IO disconnect
            await ws.send_str("41")
            record("C->S", "TEXT", "41")

    await run_once("primary")
    if test_reconnect:
        await asyncio.sleep(0.5)
        await run_once("reconnect")

    return {"node": node, "role": role, "authorized": authorized_ok, "frame_count": len(frames), "frames": frames}


async def main() -> None:
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 Chrome/130.0.0.0 Mobile Safari/537.36"}
    async with aiohttp.ClientSession(headers=headers) as session:
        # Step 1: Bootstrap guest session via /authorize (d must be 7 chars)
        auth_url = "https://minesweeper.online/authorize?s=&d=rtver01&f=en_0_1920_1080_1920_1080_1920_1080_1"
        async with session.get(auth_url, timeout=15) as resp:
            auth_status = resp.status
            auth_data = await resp.json()

        user_id = auth_data["userId"]
        ticket = auth_data["ticket"]
        sess_token = auth_data["session"]
        main_node = f"main{1 + (user_id % 10)}"

        main_rpcs = [
            ("GetRanksTableWS", None),
            ("CheckActiveArenaWS", None),
            ("GetActiveDuelWS", None),
            ("GetPvpDataWS", None),
            ("GetAllEventsWS", None),
            ("GetGuidesWS", None),
            ("GetHofTableWS", None),
            ("GetHelpPageWS", {"lang": "en", "page": "gameplay"}),
            ("GetTalentsDataWS", None),
            ("GetArenaDataWS", None),
            ("GetQuestsWS", None),
        ]

        captures = []
        captures.append(await capture_node(session, main_node, "main", ticket, sess_token, rpcs=main_rpcs, send_ping_probe=True, test_reconnect=True))
        captures.append(await capture_node(session, "chat1", "chat", ticket, sess_token, rpcs=[("GetContactsWS", None)]))
        captures.append(await capture_node(session, "watcher1", "watcher", ticket, sess_token, rpcs=None))
        captures.append(await capture_node(session, "lon2", "game", ticket, sess_token, rpcs=None, send_ping_probe=True))

        result = {
            "captured_at": now_iso(),
            "tool": f"aiohttp/{aiohttp.__version__}",
            "client_version_sent": CLIENT_VERSION,
            "authorize_http_status": auth_status,
            "authorize_redacted": redact_obj(auth_data),
            "routed_main_node": main_node,
            "nodes_captured": len(captures),
            "total_frames": sum(c["frame_count"] for c in captures),
            "captures": captures,
        }
        OUT_FILE.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Captured {result['total_frames']} frames across {result['nodes_captured']} nodes (main={main_node}).")


if __name__ == "__main__":
    asyncio.run(main())
