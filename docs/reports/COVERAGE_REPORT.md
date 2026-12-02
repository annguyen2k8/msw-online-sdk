# Runtime Verification Coverage Report

Generated from [FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json), [RPC_VERIFICATION.json](../../protocol/runtime/RPC_VERIFICATION.json), and [EVENT_VERIFICATION.json](../../protocol/runtime/EVENT_VERIFICATION.json).

## Exact Verification Counts

| Metric | Count | Details |
| :--- | :---: | :--- |
| **Controllers discovered (static)** | **250** | From `assets/index-1064.js` |
| **Controllers runtime-response-verified** | **5** | `GetRanksTableWS`, `CheckActiveArenaWS`, `GetActiveDuelWS`, `GetPvpDataWS`, `GetContactsWS` |
| **Controllers runtime-invoked (no response in window)** | **7** | `GetAllEventsWS`, `GetGuidesWS`, `GetHofTableWS`, `GetTalentsDataWS`, `GetHelpPageWS`*, `GetArenaDataWS`, `GetQuestsWS` |
| **Controllers static-only** | **238** | Not invoked during non-destructive guest capture |
| **Unresolved runtime controllers** | **0** | All invoked controllers mapped to static definitions |
| **Typed events discovered (static)** | **47** | `class extends Z` |
| **Typed events runtime-observed** | **2** | `ApiEvent`, `ContactsEvent` |
| **Protocol/control events discovered** | **9** | `connect`, `disconnect`, `connect_error`, `authorized`, `session_revoked`, `server_error`, `response`, `request`, `p` |
| **Protocol/control events verified** | **6** | `connect`, `disconnect`, `authorized`, `response`, `request`, `p` (`server_error` also observed in Run #1) |
| **Unknown message types** | **0** | None observed |
| **Nodes runtime-verified (WSS + `authorized`)** | **4 / 76** | `main5`, `chat1`, `watcher1`, `lon2` |
| **Total captured frames** | **51** | `S->C`: 25, `C->S`: 26 |

*\*`GetHelpPageWS` returned `ApiEvent` in Run #1; in the normalized Run #2 capture ([raw_capture_redacted.json](../../evidence/LIVE_VERIFIED/raw_capture_redacted.json)) its response was not received before the per-RPC timeout.*

## Gaps & Limitations
- **238 static-only controllers** (gameplay clicks, authenticated economy/market, moderation/admin, duels, and mutations) were not invoked to preserve non-destructive, guest-only scope.
- **45 typed push events** (e.g., `InitGameEvent`, `GameClickEvent`, `NewMessageEvent`) were not triggered without active gameplay or chat participation.
