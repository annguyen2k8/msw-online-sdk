# Data Schemas

Extracted from [evidence/authorize_redacted.json](../../evidence/LIVE_VERIFIED/authorize_redacted.json), [assets/index-1064.js](../../assets/index-1064.js), and normalized in [schemas/schemas.json](../../protocol/schemas/schemas.json).

## 1. `/authorize` Response Schema (Verified)

```json
{
  "session": "<REDACTED>",
  "sessionId": "<REDACTED>",
  "ticket": "<REDACTED>",
  "ticketExpiresAt": 1795717016000,
  "royaleCode": null,
  "userId": 61242227,
  "user": {
    "createdAt": "2026-11-26T18:11:56.982Z",
    "country": "US",
    "username": null,
    "shadow": null,
    "id": 61242227,
    "hidden": false,
    "premiumTo": null,
    "eliteAt": null,
    "storage": null
  },
  "geolocation": [34.0544, -118.2441],
  "geoCountry": "US",
  "maintenanceFor": [],
  "serverTime": 1795716716987,
  "isNewUser": true,
  "walletEnabled": null,
  "isPremium": null,
  "isPro": null
}
```

## 2. WebSocket RPC Frame Schemas (Discovered in `js`)

- **Client-to-Server `"request"`**:
  `[controller: string, req: object | null, reqId: number, clientVersion: 1064]`
- **Server-to-Client `"response"`**:
  `[reqId: number, handlerName: string, payload: array]`
  - ISO-8601 UTC timestamps matching `/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/` are recursively hydrated into `Date` objects by `js.c177()`.

## 3. Compiled Enums (Discovered in `assets/index-1064.js`)

- **Click/Control Mode (`Ia`)**: `LEFT_CLICK = 1`, `LEFT_RIGHT_CLICK = 2`, `DISABLED = 3`, `FAST_CLICKS = 5`
- **Additional Enum (`schemas/schemas.json`)**: 2 compiled TypeScript/JS reverse-mapped enums extracted; controller-specific request keys for 233/250 controllers are cataloged in [websocket/controllers.json](../../protocol/websocket/controllers.json).

## 4. Runtime-Verified Payload Schemas

Observed in [protocol/runtime/FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json):
- `GetRanksTableWS` -> `{"ranksCount": {"count100": int, ...}}`
- `CheckActiveArenaWS` -> `{"activeArenaId": null|int, "activeArenaExpired": bool}`
- `GetActiveDuelWS` -> `{"activeDuelId": null|int, "activeLobbyCode": null|str, "activeServer": null|str}`
- `GetPvpDataWS` -> `{"activeDuelId": null|int, "activeLobbyCode": null|str, "activeServer": null|str, "mmr": null|int}`
- `GetContactsWS` -> emits `ContactsEvent` `[[]]` followed by `ApiEvent` `[null]`.
- Full static & runtime request/response schemas for all 250 controllers: [protocol/REQUEST_SCHEMAS.json](../../protocol/REQUEST_SCHEMAS.json) and [protocol/RESPONSE_SCHEMAS.json](../../protocol/RESPONSE_SCHEMAS.json).
