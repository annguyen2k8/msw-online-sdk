# Executive Summary

## Target
- **URL**: `https://minesweeper.online/`
- **Client Build**: `1064` (`/js/index-1064.js`, `/js/vendor-1064.js`, `/js/en-1064.js`, `/css/styles-1064.css`)
- **Observation Window**: `2026-11-26T18:08:44Z` – `2026-11-26T18:14:17Z`

## Key Architectural Findings

1. **RPC-over-Socket.IO Architecture**: Unlike traditional REST/GraphQL SPAs, `minesweeper.online` performs almost all application logic over **Socket.IO (Engine.IO v4, protocol v5)** on path `/mine-websocket`. HTTP is used only for static assets, SSR/SPA shell delivery, `/authorize` session bootstrap, and `/ping` latency probes.
2. **Distributed Multi-Role Server Topology**: The frontend bundle (`fe.a93.production`) defines **76 production server nodes** across 10 roles (`main`, `assist`, `http`, `worker`, `watcher`, `chat`, `hint`, `factory`, `command`, and regional `game` servers across EU, NA, SA, AS, AU, AF).
3. **250 WebSocket RPC Controllers**: Every client-to-server action subclasses `_` and emits a `"request"` frame `[controller, req, reqId, 1064]` to the role-appropriate subdomain (`main1..10`, `chat1`, `watcher1`, `hint1..4`, or regional `game` server).
4. **47 Typed Server-Push Events**: Server-to-client `"response"` frames dispatch either RPC callbacks (`ApiEvent`, `SkipEvent`) or 45 typed push/broadcast events (`InitGameEvent`, `GameClickEvent`, `NewMessageEvent`, etc.).
5. **204 SPA Routes & 280 Sitemap URLs**: All non-asset paths return `HTTP 200` with the SPA shell (`30,555` bytes, or `47,542` bytes for `/` with `#homepage` SSR), routed client-side via `r202`.

## Summary Metrics

| Metric | Count | Status |
| :--- | :---: | :--- |
| Unique HTTP Endpoints | 11 | Verified |
| WebSocket RPC Controllers | 250 | Discovered (from bundle) |
| WebSocket Typed Event Classes | 47 | Discovered (from bundle) |
| WebSocket Protocol Events | 9 | Discovered / Handshake Verified |
| Production Server Nodes | 76 | Discovered (9 `/ping` verified) |
| SPA Routes (`r202`) | 204 | Discovered (4 HTTP-verified) |
| Sitemap URLs | 280 | Verified |
| Compiled Enums | 2 | Discovered |

## Runtime WebSocket Verification Update

Runtime verification was executed via `aiohttp` Engine.IO v4 / Socket.IO v5 client ([runtime/README.md](RUNTIME_VERIFICATION.md), [runtime/COVERAGE_REPORT.md](COVERAGE_REPORT.md)):
- **51 WebSocket frames** captured across **4 nodes** (`main5`, `chat1`, `watcher1`, `lon2`), all completing `OPEN` -> `CONNECT` -> `authorized`.
- **5 RPC controllers** runtime-response-verified (`GetRanksTableWS`, `CheckActiveArenaWS`, `GetActiveDuelWS`, `GetPvpDataWS`, `GetContactsWS`), **7** runtime-invoked, **238** static-only, **0** unresolved.
- **2 / 47** typed events (`ApiEvent`, `ContactsEvent`) and **6 / 9** protocol events (`connect`, `disconnect`, `authorized`, `response`, `request`, `p`) verified at runtime.

## Protocol Completeness & Controller Mapping Update

Full catalog built in [protocol/README.md](PROTOCOL_CATALOG.md) ([protocol/analysis/SCHEMA_COVERAGE.json](../../protocol/analysis/SCHEMA_COVERAGE.json)):
- **250 / 250** controllers mapped in `protocol/controllers/` (**226** complete static mapping, **24** partial, **0** unresolved).
- **Communication classes**: `request-response` (**224**), `fire-and-forget` (**22**), `event-subscription` (**3**), `unknown` (**1**).
- **Combined runtime verification** (Run #2 + selective 6s check): **10** `runtime-response-verified`, **2** `runtime-invoked`, **238** `static-only`.
