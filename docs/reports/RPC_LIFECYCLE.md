# RPC Lifecycle & Correlation

Derived from `js` and `y` in [../assets/index-1064.js](../../assets/index-1064.js) and verified against [../runtime/FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json).

## 1. Request ID Generation & Correlation (`js.e46`)

- **Callback present (`request-response`)**: `js.c173` increments sequentially from `1000` to `10000` (wrapping back to `1000` at `>= 10000`). The callback is stored in `js.c172[reqId]` and emitted as `["request", [controller, req, reqId, 1064]]`.
- **No callback (`fire-and-forget`)**: `reqId` is `0`; no entry is stored in `js.c172`.
- **Server-push events (`null` `reqId`)**: Confirmed at runtime on `chat1` (`["response", [null, "ContactsEvent", [[]]]]`).

## 2. Response Dispatch (`js.c176`)

When `"response"` arrives as `[reqId, handlerName, payload]`:
1. `js.c177(payload)` recursively converts ISO-8601 UTC strings (`YYYY-MM-DDTHH:mm:ss.SSSZ`) into `Date` objects.
2. If `handlerName === "SkipEvent"`: deletes `js.c172[reqId]` without invoking the callback.
3. If `handlerName === "ApiEvent"`: invokes `js.c172[reqId](payload[0])` and deletes `js.c172[reqId]`.
4. Otherwise: dispatches `qn[handlerName](payload)` to the `@ue(EventClass)` static handler.

## 3. Queuing, Rate Limiting, & Disconnects

- **Pre-auth Queue**: Calls made before `"authorized"` are queued in `js.p58[node]` and expire after `60,000ms` (`js.r209`).
- **Rate Limit**: `y.r188` enforces a `125ms` per-node interval for non-`game` roles unless `skipRateLimit = true`.
- **Idle Game Disconnect**: `js.i115` disconnects `game` sockets after `3,600,000ms` (1 hour) of inactivity.
