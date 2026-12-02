# Minesweeper Online Ecosystem Feature Map

Complete mapping of all **19 navigation menu categories** and **5 toolbar buttons** (`Home`, `Chat`, `Profile`, `Theme`, `Language`) to UI routes, HTTP endpoints, WebSocket RPC controllers, roles, push events, safety classifications, and verification levels. Machine-readable source: [FEATURE_MAP.json](FEATURE_MAP.json). Full 250-controller matrix: [COVERAGE_MATRIX.md](COVERAGE_MATRIX.md).

## Verification Level Legend

- `RUNTIME_VERIFIED`: Verified against live server responses using an authorized guest session.
- `STATIC_VERIFIED`: Confirmed in `assets/index-1064.js`, `evidence/LIVE_VERIFIED/homepage.html`, or `evidence/LIVE_VERIFIED/sitemap.xml`.
- `UI_VERIFIED`: Observed in homepage HTML navigation/DOM.
- `MOCK_VERIFIED`: Verified only against local mock servers in unit/integration tests.
- `UNVERIFIED`: Not yet confirmed.

## Menu & Toolbar Summary

| # | Category | Role | Primary Verified Controllers / Mechanism | Verification Status | SDK Surface |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | Standard mode | `main`/`game` | `GetDifficultyWS`, `GetMinesLimitWS`, `StartGameWS`, `ClickWS` | `RUNTIME_VERIFIED` (difficulty/limits); `STATIC_VERIFIED` (play) | `client.gameplay` |
| 2 | No guessing mode | `main`/`game` | `GetDifficultyWS`, `StartGame2WS`, `Click2WS` | `RUNTIME_VERIFIED` (difficulty); `STATIC_VERIFIED` (play) | `client.gameplay` |
| 3 | Multiplayer | `main`/`watcher` | `GetPvpDataWS`, `GetActiveDuelWS`, `CreateLobbyWS`, `JoinQueueWS` | `RUNTIME_VERIFIED` (PvP/Duel info); `STATIC_VERIFIED` (lobby/queue) | `client.multiplayer` |
| 4 | Leaderboards & Stats | `main` | `GetRanksTableWS`, `GetHofTableWS`, `GetPlayersOnlineCountWS`, `FetchPlayersOnlineTableWS`, `FetchUserStatTableWS`, `FetchBestResultTableWS`, `GetScoresTableWS` | `RUNTIME_VERIFIED` | `client.leaderboards` |
| 5 | Quests | `main` | `GetQuestsWS`, `FetchQuestTableWS`, `CollectQuestWS` | `RUNTIME_VERIFIED` (`GetQuestsWS`, `FetchQuestTableWS`); `STATIC_VERIFIED` (others) | `client.quests` |
| 6 | Arena | `main` | `CheckActiveArenaWS`, `GetArenaDataWS`, `FetchArenaTableWS`, `FetchArenaBestResultTableWS`, `StartArenaWS` | `RUNTIME_VERIFIED` (read/table APIs); `STATIC_VERIFIED` (mutations) | `client.arena` |
| 7 | Equipment | `main` | `GetEquipmentDataWS`, `GetTalentsDataWS`, `GetTalentPointsTableWS`, `GetMercySystemWS` | `RUNTIME_VERIFIED` (read APIs); `STATIC_VERIFIED` (mutations) | `client.equipment` |
| 8 | Marketplace | `main` | `GetMarketPriceWS`, `GetEstPriceWS`, `GetItemsPriceWS`, `FetchTradeTableWS`, `FetchExchangeTableWS`, `CheckExchangesExistWS`, `CheckSuccessExchangesWS`, `CheckSuccessTradesWS` | `RUNTIME_VERIFIED` (read/table APIs); `STATIC_VERIFIED` (mutations) | `client.marketplace` |
| 9 | Events | `main` | `GetEventShopDataWS`, `GetAllEventsWS`, `BuyEventShopSlotWS` | `RUNTIME_VERIFIED` (`GetEventShopDataWS`, `GetAllEventsWS`); `STATIC_VERIFIED` (shop buys) | `client.events_api` |
| 10 | Championship | `main` | `GetAllChampsWS`, `GetChampLobbiesWS`, `FetchChampBestResultTableWS` | `RUNTIME_VERIFIED` (GetAllChampsWS); `STATIC_VERIFIED` (others) | `client.championship` |
| 11 | My profile | `main` | `SearchUserWS`, `GetUserDetailDataWS`, `GetUserInfoWS` | `RUNTIME_VERIFIED` | `client.player` / root methods |
| 12 | Chat | `chat` | `GetContactsWS`, `ContactsEvent`, `InitChatWS`, `LoadMoreWS` | `RUNTIME_VERIFIED` (GetContactsWS + ContactsEvent); `STATIC_VERIFIED` (others) | `client.chat` |
| 13 | Help | `main` | `GetHelpPageWS`, `GetGuidesWS` | `RUNTIME_VERIFIED` | `client.help` |
| 14 | Premium account | `main` / HTTP | `/authorize` entitlement flags, `CheckPaidInvoiceWS` | `RUNTIME_VERIFIED` (`/authorize`); `STATIC_VERIFIED` (invoices) | `client.account` |
| 15 | Shop | `main` | `GetShopDataWS`, `CheckSpecialOffersWS`, `BuyStoreSlotWS` | `RUNTIME_VERIFIED` (GetShopDataWS); `STATIC_VERIFIED` (mutations) | `client.shop` |
| 16 | World Efficiency Cup | `main` | `RoyaleBlock` (`hi.R23.wec4`) + `GetAllChampsWS` / `FetchChampBestResultTableWS` | `STATIC_VERIFIED` (WEC config); `RUNTIME_VERIFIED` (`GetAllChampsWS`) | `client.championship` |
| 17 | Account | `main` / HTTP | `/authorize`, `SignInWS`, `RegisterWS`, `User2faWS` | `RUNTIME_VERIFIED` (`/authorize`); `STATIC_VERIFIED` + `MOCK_VERIFIED` (`SignInWS`, `User2faWS`) | `client.auth`, `client.account` |
| 18 | Device theme | Client-only | `Pe` class (`""`, `"classic"`, `"fitebone"`) | `STATIC_VERIFIED` | UI-only |
| 19 | Language | HTTP / Static | `A.A28` (`/<lang>/`, `/js/<lang>-1064.js`) | `STATIC_VERIFIED` | `client.help` (`lang` param) |

**Toolbar Buttons**: `Home` (`/`), `Chat` (`/chat` -> #12), `Profile` (`/profile` -> #11), `Theme` (`Pe` -> #18), `Language` (`A.A28` -> #19).
