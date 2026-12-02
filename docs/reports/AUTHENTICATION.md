# Authentication & Session Architecture

Observed from [evidence/homepage.html](../../evidence/LIVE_VERIFIED/homepage.html), [evidence/authorize_redacted.json](../../evidence/LIVE_VERIFIED/authorize_redacted.json), [evidence/authorize_headers.txt](../../evidence/LIVE_VERIFIED/authorize_headers.txt), and `u` / `js` in [assets/index-1064.js](../../assets/index-1064.js).

## 1. Bootstrap Flow (`GET /authorize`)

On initial page load, an inline `<script>` in `homepage.html` immediately issues an asynchronous `XMLHttpRequest` before the main bundle even finishes loading:

```text
GET /authorize?s=<localStorage._session>&d=<localStorage._di>&f=<fingerprint>
```

- `s`: Stored `localStorage["_session"]` token (empty string for new guests).
- `d`: Persistent 7-character random device ID `localStorage["_di"]`.
- `f`: Client environment string joined by `_`:
  `[navigator.language, timezoneOffset, screen.width, screen.height, outerWidth, outerHeight, innerWidth, innerHeight, devicePixelRatio]`

### Response
- Sets HTTP cookie `connect.sid` (`Path=/; HttpOnly`).
- Returns `application/json` with `cache-control: no-store` containing:
  - `session`, `sessionId`, `ticket`, `ticketExpiresAt`
  - `userId`, `user` object (creates a guest user record on first visit; `isNewUser: true`)
  - `geolocation`, `geoCountry`, `serverTime`, `maintenanceFor`
  - `royaleCode`, `walletEnabled`, `isPremium`, `isPro`
  - Ban/deletion flags if applicable (`deleteRequest`, `ban`, `banId`, `banIp`, `banIpLimit`, `banRoyale`).
- Client stores `session` in `localStorage["_session"]`.

## 2. WebSocket Ticket Authentication

When `js.c176(node)` opens a Socket.IO connection to `wss://<node>.minesweeper.online/mine-websocket`:
- Sends `auth: { ticket: u.t56, session: u.s149 }` in the Socket.IO handshake.
- Server responds with `"authorized"` containing refreshed `{ sessionId, ticket, ticketExpiresAt }`, which `u.u99(a)` updates in memory.
- If `connect_error` returns `data.code` `"SESSION_CLOSED"` or `"SESSION_INVALID"`, the client disconnects and reloads the page.
- If `"session_revoked"` arrives with matching `sessionId` and `reason !== 1`, all sockets are disconnected, `localStorage._session` is removed, and the page reloads.

## 3. 2FA & Account Flows

- `sessionStorage.getItem("user2fa")` temporarily caches `{ token, session }` during `purpose === "login"` 2FA flows.
- Login, registration, password reset, and logout are handled via WebSocket RPC controllers (`role="main"`) rather than REST endpoints.
