# Compatibility Matrix (`minesweeper-sdk 0.1.1`)

## Environment & Runtime Compatibility

| Component | Version / Status | Notes |
| :--- | :--- | :--- |
| **Platform** | Android 16 / aarch64 / Termux | Verified |
| **Python** | `3.14.10` | Verified (`compileall`, `pytest`, `build`, isolated wheel venv) |
| **aiohttp** | `3.14.5` | Verified (HTTP + WebSocket + mock server tests) |
| **Engine.IO** | v4 (`0`, `1`, `2`, `3`, `4` text frames) | Verified against live & mock servers |
| **Socket.IO** | v5 (`0`, `1`, `2`, `3`, `4` text frames; `/mine-websocket`) | Verified against live & mock servers |
| **Binary Frames** | Unsupported | Explicitly rejected with `ProtocolError` |
| **mypy / ruff** | Not installed in Termux | `python3 -m compileall` passed; static type-checkers unavailable |

## Protocol Interoperability Boundaries

- **Verified Live**: `/authorize` (7-char `device_id`), `/ping`, Engine.IO v4 `OPEN`/`PING`/`PONG`, Socket.IO v5 `CONNECT`/`DISCONNECT`/`authorized`/`request`/`response`/`p`, and 10 read-only RPC controllers (`ApiEvent`, `ContactsEvent`).
- **Client-Side Assumptions**: `125ms` non-game rate limit (`y.r188` client policy), `1000..10000` `reqId` range (`js.e46`), and `PublicReadOnly`/`SessionScoped` safety gating.
- **Unverified Live**: 238 `static-only` controllers, 2 `runtime-invoked` controllers (`GetAllEventsWS`, `GetArenaDataWS`), and 45 unobserved typed events.
