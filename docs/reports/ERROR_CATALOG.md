# Error Catalog

Documented from `js.c176` in [../assets/index-1064.js](../../assets/index-1064.js) and runtime observations.

| Error / Signal | Layer | Trigger / Condition | Observed Behavior |
| :--- | :--- | :--- | :--- |
| `42["server_error", ""]` | Socket.IO Event | Runtime-observed in Run #1 when `{}` was sent to parameterless controllers expecting `req = null` | Client throws `Error("Server error: " + a)` |
| `connect_error` (`SESSION_CLOSED` / `SESSION_INVALID`) | Socket.IO Lifecycle | Invalid or expired `ticket`/`session` in `CONNECT` handshake | Client disconnects socket and reloads page after `1000ms` |
| `session_revoked` (`{sessionId, reason}`) | Socket.IO Event | Session invalidated server-side (`reason !== 1`) | Disconnects all sockets, clears `localStorage._session`, reloads page |
| `SkipEvent` | `"response"` handler | Server cancels/skips pending callback `[reqId, "SkipEvent", ...]` | Deletes `js.c172[reqId]` silently |
| `TooManyRequestsEvent` | Typed Event (`Z`) | Rate limit exceeded | Handled via `qn["TooManyRequestsEvent"]` |
| `OldVersionEvent` | Typed Event (`Z`) | Client version (`1064`) outdated | Handled via `qn["OldVersionEvent"]` |
| `GameMaintenanceEvent` / `GameDdosEvent` / `GameLockEvent` | Typed Event (`Z`) | Server maintenance, DDoS protection, or game lock | Handled via `qn[...]` |
| `HTTP 400` on `/authorize` | HTTP Bootstrap | Runtime-observed when `d` (device ID) length != 7 chars | Returns `text/html` instead of `application/json` |
