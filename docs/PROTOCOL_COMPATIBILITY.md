# Protocol Compatibility

## Supported (evidence-backed)
- Engine.IO v4 + Socket.IO v5 WebSocket transport (`/mine-websocket`, `EIO=4&transport=websocket`).
- RPC framing `[controller, req, reqId, clientVersion]`, response correlation by `reqId`, `ApiEvent`/`SkipEvent`.
- Role endpoint mapping (STATIC_VERIFIED): `main=main1+(userId%10)`, `hint=hint1+(userId%4)`, `chat=chat1`, `watcher=watcher1`, `game` requires explicit selected node.
- Game server catalog from `fe.a93[production|development]` (STATIC_VERIFIED). User-selectable game nodes: `role=="game" && continent!=null`; `continent:null` are extra instances, not independent selectable regions.
- `_best` selection (STATIC_VERIFIED): geo rank by haversine with `distanceFactor`/`cnDistanceFactor`, staggered probes every 5s, first successful probe wins. Ping: `GET https://{node}.minesweeper.online/ping`, timeout 6s, body `"OK"`.
- Instance resolution (STATIC_VERIFIED): `[parent, ...extraInstances].filter(!maintenanceFor).userId % len`.
- Server change (STATIC_VERIFIED): frontend stores preference and navigates home (`/`); no fake server-change RPC observed.
- Safety guards: no automatic resend for ambiguous/auth state-changing flows; no automatic failover for identity-bound roles; no switch on pending RPCs.

## Unknown / Not Claimed
- Session/ticket portability across game nodes/roles: **UNKNOWN**. SDK does not assume portability.
- Backend contract for `maintenanceFor`, `useCache`, per-port routing, `/servers` route behavior: **UNKNOWN**.
- All `_best` probes failed behavior: observed code has no explicit final fallback branch; SDK returns `fallback_required=True` and does not guess.
- Assist/factory/http/worker/command runtime role routing beyond topology presence: **UNKNOWN** (resolver returns explicit UNKNOWN).

## Not Supported / Unsafe
- Automatic identity-bound failover (`main`, `hint`).
- Implicit server change by fabricating RPCs.
- Session file mutation by server selection.
- OTP auto-resubmit on ambiguous verify timeout.

## Endpoint Role Classification (source/protocol evidence)

| Group | Endpoint(s) | Resolver / source | Server context | Status |
|---|---|---|---|---|
| Global HTTP bootstrap | `GET {config.base_url}/authorize` | `HttpBootstrapClient.authorize()`; `config.base_url` default `https://minesweeper.online` | Global/auth bootstrap; not game-node specific | STATIC_VERIFIED (endpoint exists); game-server scoping UNKNOWN |
| Global HTTP ping default | `GET {config.base_url}/ping` when host omitted | `HttpBootstrapClient.ping(host=None)` | Global/default base URL | Code-verified; backend role semantics UNKNOWN |
| Node HTTP ping probe | `GET {scheme}://{host}/ping` (node host) | `server_selection.GameServerNode.ping_url`, `probe_http_ping()`, `HttpBootstrapClient.ping(host=...)` | Node-specific; used for game server selection probes and optional host ping | STATIC_VERIFIED for frontend game ping behavior |
| Authentication WS RPC | `SignInWS`, `User2faWS` on role `main` | `controller role=main` in protocol; `client._send_main_auth_rpc()` connects role `main` | Main role endpoint via `RoleEndpointResolver` (`main1+(userId%10)`) | STATIC_VERIFIED |
| Role WS endpoints | `wss://{node}.{base_domain}{ws_path}/?EIO=4&transport=websocket` (prod) / local/dev variants | `RoleEndpointResolver` + `RoleConnection`/`RoleManager` | Role-specific: main/hint/chat/watcher/game; game requires selected/resolved game node | STATIC_VERIFIED mappings for main/hint/chat/watcher/game; assist/factory/etc UNKNOWN |
| RPC endpoints | 250 Socket.IO `request` controllers by `protocol/controllers/*.json` role | `ControllerRegistry` + `RPCDispatcher` + `RoleManager` | Role from controller metadata; transport selected by role connection | STATIC_VERIFIED (metadata); no HTTP RPC transport in SDK |
| Game-server-specific HTTP | None identified in SDK source | N/A | N/A | UNKNOWN / no evidence in current SDK/protocol artifacts |

Notes: session portability across game servers is **UNKNOWN**. SDK must not auto-switch servers on RPC/network failures or assume game HTTP endpoints.
