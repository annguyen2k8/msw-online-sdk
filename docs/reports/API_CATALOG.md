# API Catalog

Complete catalog of verified HTTP endpoints and discovered WebSocket RPC controllers. Machine-readable data is stored in [http-api/endpoints.json](../../protocol/http-api/endpoints.json) and [websocket/controllers.json](../../protocol/websocket/controllers.json).

## 1. HTTP Endpoints (11 Verified)

| Method | Path / URL | Category | Auth | Status | Evidence |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `GET` | `https://minesweeper.online/` | Document SSR + SPA | No | 200 | [homepage.html](../../evidence/LIVE_VERIFIED/homepage.html) |
| `GET` | `https://minesweeper.online/<spa-route>` | SPA Shell Fallback | No | 200 | `curl` on `/new-game`, `/ranking`, `/logout` |
| `GET` | `https://minesweeper.online/authorize?s=&d=&f=` | Session & Ticket Bootstrap | No | 200 | [authorize_redacted.json](../../evidence/LIVE_VERIFIED/authorize_redacted.json) |
| `GET` | `https://minesweeper.online/ping` | Healthcheck | No | 200 | `curl` (`OK`) |
| `GET` | `https://<node>.minesweeper.online/ping` | Latency / Healthcheck | No | 200 / 301 | `curl` on 9 subdomains (`ps.h39`) |
| `GET/POST` | `https://<node>.minesweeper.online/mine-websocket/?EIO=4&transport=polling` | Socket.IO Polling | No (handshake) | 200 | [socketio_handshake_headers.txt](../../evidence/LIVE_VERIFIED/socketio_handshake_headers.txt) |
| `GET` | `https://minesweeper.online/robots.txt` | Crawler Rules | No | 200 | [robots.txt](../../evidence/LIVE_VERIFIED/robots.txt) |
| `GET` | `https://minesweeper.online/sitemap.xml` | Sitemap (280 URLs) | No | 200 | [sitemap.xml](../../evidence/LIVE_VERIFIED/sitemap.xml) |
| `GET` | `https://minesweeper.online/img/manifest/en.webmanifest` | PWA Manifest | No | 200 | [en.webmanifest](../../assets/en.webmanifest) |
| `GET` | `https://minesweeper.online/img/icons2/browserconfig.xml` | MS Tile Config | No | 200 | [browserconfig.xml](../../assets/browserconfig.xml) |
| `GET` | `https://minesweeper.online/js/*-1064.js`, `/css/styles-1064.css` | Static Bundles | No | 200 | `assets/` |

No GraphQL (`/graphql`), REST `/api/*`, or `EventSource` (SSE) endpoints were observed.

## 2. WebSocket RPC Controllers (250 Discovered)

All 250 controllers subclass `_` in [assets/index-1064.js](../../assets/index-1064.js) and are dispatched via `y.r188(...)` as Socket.IO `"request"` events.

### Breakdown by Role
- `main`: 222 controllers
- `chat`: 13 controllers
- `game`: 9 controllers
- `watcher`: 5 controllers
- `hint`: 1 controller

### Breakdown by Functional Category
- `profiles_and_leaderboards`: 69
- `economy_and_payments`: 55
- `general`: 41
- `competitive_and_events`: 29
- `auth_and_account`: 19
- `chat`: 13
- `moderation_and_admin`: 9
- `gameplay`: 9
- `spectator_and_queue`: 5
- `hints`: 1

### Notable Controllers by Role

#### `game` (9 controllers)
`StartGameWS`, `StartGame2WS`, `ClickWS`, `Click2WS`, `GameCommandWS`, `GameCommand2WS`, `JoinGameWS`, `LeaveGameWS`, `GetGameStateWS` (exact full list with request keys in [websocket/controllers.json](../../protocol/websocket/controllers.json)).

#### `watcher` (5 controllers)
`JoinQueueWS`, `ActualiseQueueWS`, `LeaveQueueWS`, `WatchGameWS`, `UnwatchGameWS` (see [websocket/controllers.json](../../protocol/websocket/controllers.json) for all 5).

#### `hint` (1 controller)
Hint/solver controller on `hint1..hint4.minesweeper.online` (see [websocket/controllers.json](../../protocol/websocket/controllers.json)).

#### `chat` (13 controllers)
Chat channel initialization, message sending, loading history, moderation/marking (see [websocket/controllers.json](../../protocol/websocket/controllers.json)).

#### `main` (222 controllers)
Includes `TrackViewWS`, `GetUserDetailDataWS`, `GetRanksTableWS`, `CheckActiveArenaWS`, `GetWheelDataWS`, `QuitDuelWS`, `GetActiveDuelWS`, `GetMarketPriceWS`, `GetEstPriceWS`, `GetItemsPriceWS`, and 212 more in [websocket/controllers.json](../../protocol/websocket/controllers.json).

## 3. Runtime Verification Status

See [runtime/RPC_VERIFICATION.json](../../protocol/runtime/RPC_VERIFICATION.json) and [runtime/COVERAGE_REPORT.md](COVERAGE_REPORT.md):
- **Runtime-response-verified (5 in Run #2 + 5 in selective 6s check = 10)**: `GetRanksTableWS`, `CheckActiveArenaWS`, `GetActiveDuelWS`, `GetPvpDataWS`, `GetContactsWS`, `GetGuidesWS`, `GetHofTableWS`, `GetHelpPageWS`, `GetTalentsDataWS`, `GetQuestsWS`.
- **Runtime-invoked (2 remaining in 6s window)**: `GetAllEventsWS`, `GetArenaDataWS`.
- **Static-only (238)**; **Unresolved (0)**. Full per-controller catalog: [protocol/CONTROLLER_CATALOG.md](CONTROLLER_CATALOG.md).
