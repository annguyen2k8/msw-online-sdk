# Runtime Connection Lifecycle

Observed across 51 frames on `main5` (including reconnect), `chat1`, `watcher1`, and `lon2` ([FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json)).

## 1. HTTP Bootstrap (`GET /authorize`)
- Requires a **7-character** device ID `d` (e.g. `d=rtver01`); a 9-character `d` returned `HTTP 400` (`text/html`).
- Returns `HTTP 200` (`application/json`) with `session`, `sessionId`, `ticket` (a signed `base64.sig` token containing `kind: "session-ticket"`, `sid`, `uid`, `sh`, `iat`, `exp`), `ticketExpiresAt`, `userId`, and `user`.
- Client routes `main` role to `main{1 + userId % 10}` (`main5` in our capture).

## 2. WebSocket Handshake & Authorization
1. **Engine.IO OPEN (`S->C`, `0{...}`)**:
   `{"sid":"<REDACTED>","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}`
2. **Socket.IO CONNECT (`C->S`, `40{...}`)**:
   `40{"ticket":"<REDACTED>","session":"<REDACTED>"}`
3. **Socket.IO CONNECT ACK (`S->C`, `40{...}`)**:
   `40{"sid":"<REDACTED>"}`
4. **Application Authorization (`S->C`, `42["authorized", ...]`)**:
   `["authorized",{"ticket":"<REDACTED>","sessionId":"<REDACTED>","ticketExpiresAt":1795718086000}]`

## 3. Heartbeat, Disconnect & Reconnect
- **Engine.IO Ping/Pong**: Server sent `2` (`PING`) at ~4s intervals; client replied `3` (`PONG`) (2 `PING` / 2 `PONG` observed).
- **Application Volatile Ping**: Client sent `420["p"]` (Socket.IO `EVENT` with ack id `0`) on `main5` and `lon2`; both replied `430[]` (Socket.IO `ACK` `0`).
- **Disconnect & Reconnect**: Client sent `41` (Socket.IO `DISCONNECT`), closed WS, and re-established a fresh `OPEN` -> `CONNECT` -> `authorized` cycle on `main5`.
