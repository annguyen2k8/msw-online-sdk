# WebSocket Protocol Specification

Extracted from `js` and `y` classes in [assets/index-1064.js](../../assets/index-1064.js) and verified against `https://main1.minesweeper.online/mine-websocket/`.

## 1. Transport & Handshake

- **Protocol**: Socket.IO over Engine.IO v4 (`protocol:5` in [assets/vendor-1064.js](../../assets/vendor-1064.js))
- **Endpoint**: `wss://<node>.minesweeper.online/mine-websocket`
- **Transports**: `["websocket"]` with `upgrade: false` for standard browsers; `["polling"]` for crawler user agents (`A.i160(navigator.userAgent)`).
- **Verified Engine.IO v4 Handshake Response** (`GET https://main1.minesweeper.online/mine-websocket/?EIO=4&transport=polling`):
  ```text
  0{"sid":"0BfqDb5r3S3EcINnB0dg","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}
  ```
- **Socket.IO Auth Payload** (sent during Socket.IO namespace `CONNECT`):
  ```json
  {
    "ticket": "<REDACTED_TICKET>",
    "session": "<REDACTED_SESSION>"
  }
  ```

## 2. Client-to-Server Events

| Event | Payload Format | Notes |
| :--- | :--- | :--- |
| `"request"` | `[controller, req, reqId, 1064]` | `reqId` is `0` (fire-and-forget) or `1000..10000` (callback). `1064` is client build version. |
| `"p"` | `volatile.emit("p", ackCallback)` | Latency probe sent to active `game` server (`vt.g183()`) every `300ms` (mobile/app) or `3000ms` (desktop). |

## 3. Server-to-Client Events

### Control & Lifecycle Events
- `"connect"`, `"disconnect"`, `"connect_error"` (if `a.data?.code` is `"SESSION_CLOSED"` or `"SESSION_INVALID"`, client disconnects and reloads page after `1000ms`)
- `"authorized"` -> payload `{ sessionId, ticket, ticketExpiresAt }`: updates ticket, flushes queued requests, starts `"p"` heartbeat
- `"session_revoked"` -> `{ sessionId, reason }`: if `reason !== 1`, disconnects all sockets, clears `localStorage._session`, reloads page
- `"server_error"` -> throws client-side Error

### `"response"` Dispatch Frame
Format: `[reqId, handlerName, payload]`
- If `handlerName === "SkipEvent"`: deletes pending callback ``c172[reqId]``
- If `handlerName === "ApiEvent"`: invokes ``c172[reqId](payload[0])`` and deletes callback
- Otherwise: invokes ``qn[handlerName](payload)`` for one of the **45 typed push events** (47 total `class extends Z` including `ApiEvent` and `SkipEvent`; see [protocol/websocket/events.json](../../protocol/websocket/events.json)).

## 4. Rate Limiting & Lifecycle

- **Client-side Rate Limit** (`y.r188`): Non-`game` roles enforce a `125ms` minimum interval between requests per node unless `skipRateLimit = true`.
- **Queue Expiration**: Requests queued while awaiting `"authorized"` expire after `60,000ms`.
- **Idle Game Disconnect**: `js.i115()` checks every `60s` and disconnects idle `game` role sockets after `3,600s` (1 hour) of inactivity.
- **Reconnect**: `reconnectionDelay: 1000ms`, `reconnectionDelayMax: 2000ms` (`game`) or `5000ms` (other roles); fallback `10,000ms` retry if `!r.active`.

## 5. Runtime Wire-Format Verification

Verified in [CONNECTION_LIFECYCLE.md](CONNECTION_LIFECYCLE.md) and [PROTOCOL_COMPARISON.md](PROTOCOL_COMPARISON.md):
- **Wire Framing**: Engine.IO `0` (OPEN), `2`/`3` (PING/PONG), `40`/`41` (Socket.IO CONNECT/DISCONNECT), `42` (EVENT), `43` (ACK) all verified on live WSS connections (`TEXT` frames only).
- **Parameterless RPC Rule**: Parameterless controllers require `req = null`; sending `{}` triggers `42["server_error", ""]`.
- **Push vs. Callback Correlation**: Server-push `ContactsEvent` arrived with `reqId = null`, whereas RPC callbacks (`ApiEvent`) echoed the integer `reqId`.
- **Protocol Completeness**: See [protocol/RPC_LIFECYCLE.md](RPC_LIFECYCLE.md), [protocol/ROLE_MAPPING.md](ROLE_MAPPING.md), and [protocol/ERROR_CATALOG.md](ERROR_CATALOG.md).
