# Controller Catalog (250 Controllers)

All 250 WebSocket RPC controllers subclass `_` in [../assets/index-1064.js](../../assets/index-1064.js) and are individually documented in `protocol/controllers/<ControllerName>.json`.

## Summary Metrics ([analysis/SCHEMA_COVERAGE.json](../../protocol/analysis/SCHEMA_COVERAGE.json))

| Dimension | Breakdown |
| :--- | :--- |
| **Total Controllers** | **250** |
| **Mapping Completeness** | `complete`: **226**, `partial`: **24**, `unresolved`: **0** |
| **Communication Class** | `request-response`: **224**, `fire-and-forget`: **22**, `event-subscription`: **3**, `unknown`: **1** |
| **Runtime Verification** | `runtime-response-verified`: **10**, `runtime-invoked`: **2**, `static-only`: **238** |

## Runtime-Response-Verified Controllers (10)

1. `GetRanksTableWS` (`main`, `req=null` -> `ApiEvent`)
2. `CheckActiveArenaWS` (`main`, `req=null` -> `ApiEvent`)
3. `GetActiveDuelWS` (`main`, `req=null` -> `ApiEvent`)
4. `GetPvpDataWS` (`main`, `req=null` -> `ApiEvent`)
5. `GetContactsWS` (`chat`, `req=null` -> `ContactsEvent` + `ApiEvent`)
6. `GetGuidesWS` (`main`, `req=null` -> `ApiEvent`)
7. `GetHofTableWS` (`main`, `req=null` -> `ApiEvent`)
8. `GetHelpPageWS` (`main`, `req={lang, page}` -> `ApiEvent`)
9. `GetTalentsDataWS` (`main`, `req=null` -> `ApiEvent`)
10. `GetQuestsWS` (`main`, `req=null` -> `ApiEvent`)

## Runtime-Invoked (No Response Within 6s Window) (2)
- `GetAllEventsWS` (`main`, `req=null`)
- `GetArenaDataWS` (`main`, `req=null`)

For full request/response schemas of all 250 controllers, see [REQUEST_SCHEMAS.json](../../protocol/REQUEST_SCHEMAS.json) and [RESPONSE_SCHEMAS.json](../../protocol/RESPONSE_SCHEMAS.json).
