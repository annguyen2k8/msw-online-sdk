# Static vs. Runtime Protocol Comparison

Comparison of [raw_capture_redacted.json](../../evidence/LIVE_VERIFIED/raw_capture_redacted.json) against [../WEBSOCKET_PROTOCOL.md](WEBSOCKET_PROTOCOL.md), [../websocket/controllers.json](../../protocol/websocket/controllers.json), [../websocket/events.json](../../protocol/websocket/events.json), and [../schemas/schemas.json](../../protocol/schemas/schemas.json).

## Verified Matches

1. **Engine.IO v4 / Socket.IO v5 Framing**: Text WebSocket frames (`TEXT`) use exact `0`, `2`, `3`, `40`, `41`, `42`, `43` prefixes; no binary frames were observed.
2. **RPC Request Tuple**: `42["request", [controller, req, reqId, 1064]]` accepted by `main5` and `chat1`.
3. **RPC Response Tuple**: `42["response", [reqId, "ApiEvent", [result]]]` confirmed on `GetRanksTableWS`, `CheckActiveArenaWS`, `GetActiveDuelWS`, `GetPvpDataWS`, and `GetContactsWS`.
4. **Server-Push Event Tuple**: `42["response", [null, "ContactsEvent", [[]]]]` confirmed on `chat1` (`reqId = null` for push events vs. integer `reqId` for RPC callbacks).
5. **Application Ping `"p"`**: `420["p"]` -> `430[]` confirmed on `main5` and `lon2`.

## Runtime Discrepancies & New Discoveries

1. **Strict `req = null` Validation on Parameterless Controllers**: Sending `{}` instead of `null` to parameterless controllers (`GetRanksTableWS`, `CheckActiveArenaWS`, `GetContactsWS`, etc.) caused the server to emit `42["server_error", ""]` in an initial test run. Sending `null` succeeded.
2. **`/authorize` Device ID (`d`) Length Validation**: Sending a 9-character `d` parameter returned `HTTP 400` (`text/html`), whereas a 7-character `d` returned `HTTP 200` (`application/json`).
3. **`ticket` Token Format**: Runtime `/authorize` revealed `ticket` is a two-part `base64url.signature` token whose decoded JSON payload contains `kind: "session-ticket"`, `sid`, `uid`, `sh`, `iat`, `exp`.
4. **Timed-Out / Unanswered Invocations in 3s Window**: `GetAllEventsWS`, `GetGuidesWS`, `GetHofTableWS`, `GetTalentsDataWS`, `GetHelpPageWS`, `GetArenaDataWS`, `GetQuestsWS` did not return a `response` within the capture window of Run #2 (note: `GetHelpPageWS` with `{"lang":"en","page":"gameplay"}` did return `ApiEvent` in Run #1).
