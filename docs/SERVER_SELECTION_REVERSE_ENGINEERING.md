# Server Selection Reverse Engineering (Minesweeper Online)

Research-only report. No SDK implementation changes in this phase.

## Evidence labels

- `STATIC_VERIFIED`: confirmed from static assets/source in repo (`assets/index-1064.js`, `protocol/websocket/topology.json`, `discovery/*`).
- `MOCK_VERIFIED`: confirmed by local mock/test behavior.
- `LIVE_VERIFIED`: confirmed against live service behavior.
- `UNKNOWN`: not proven by available evidence.

## Sources

- `assets/index-1064.js` (minified production bundle; symbols/strings below are from this file)
- `assets/en-1064.js` (i18n keys presence)
- `protocol/websocket/topology.json` (generated snapshot, source metadata points to `assets/index-1064.js (fe.a93.production)`)
- `discovery/spa_routes.json` (contains `/servers` route)

---

## 1. Catalog data model

### 1.1 Topology object (`STATIC_VERIFIED`)

Symbol: `fe.a93 = { production: {...}, development: {...} }` in `assets/index-1064.js`.

Environment selector: `Ee.e61` is `production`/`development` (seen in `Wm.i25`, `fe.g306/g307/g308/g309/g310`, connection manager). Catalog access pattern: `fe.a93[Ee.e61]`.

### 1.2 Node schema (observed fields, `STATIC_VERIFIED`)

Observed in `fe.a93` entries:

| Field | Observed on | Meaning (evidence-based) |
|---|---|---|
| `port` | all nodes | Numeric port metadata; game nodes use `443`; command uses `0`; most role nodes use 3001+ style ports in object, but WS URL builder uses hostname only (`g310` returns `wss://{node}.minesweeper.online`), no port in URL. |
| `role` | all nodes | `main`, `assist`, `http`, `worker`, `watcher`, `chat`, `hint`, `factory`, `command`, `game`. |
| `useCache` | game nodes | Boolean flag present on game nodes (`true` in observed prod game nodes). Semantics UNKNOWN. |
| `name` | game nodes | User-facing display name, e.g. `"USA, Chicago"`, `"Germany (2)"`. |
| `country` | game nodes | Country code, e.g. `US`, `DE`. |
| `ll` | game nodes | `[lat, lon]` coordinates. |
| `continent` | game nodes | `"EU"|"AS"|"NA"|"SA"|"AU"|"AF"` or `null`. |
| `extraInstances` | some selectable game nodes | Array of node IDs, e.g. `fran2.extraInstances=["fran3"]`. |
| `distanceFactor` | some game nodes | Numeric multiplier in best-server distance score (`rig1` has `1.2`). |
| `cnDistanceFactor` | some game nodes | Used when user geo country is `CN` or `HK` (`hong5` has `distanceFactor:2, cnDistanceFactor:1`). |

### 1.3 Production/development catalog (`STATIC_VERIFIED`)

Parsed from `assets/index-1064.js` `fe.a93`:

| Env | Total nodes | Role counts |
|---|---:|---|
| production | 76 | main:10, assist:10, http:4, worker:1, watcher:1, chat:1, hint:4, factory:4, command:1, game:40 |
| development | 9 | main:1, assist:1, http:1, worker:1, watcher:1, chat:1, hint:1, factory:1, game:1 |

Development game node: `game1 {role:"game", continent:"NA", country:"XX", name:"Local"}`.

Production selectable game nodes (have `continent != null`): 27. Extra/non-selectable UI instances (`continent == null`): 13. Total game role nodes: 40.

### 1.4 Production game node table (`STATIC_VERIFIED`)

| Node | Continent | Country | Name | Extra instances | Distance factors |
|---|---|---|---|---|---|
| lon2 | EU | GB | United Kingdom |  |  |
| ams2 | EU | NL | Netherlands |  |  |
| par1 | EU | FR | France |  |  |
| mad3 | EU | ES | Spain |  |  |
| fran2 | EU | DE | Germany | fran3 |  |
| fran3 | null | DE | Germany (2) |  |  |
| stock2 | EU | SE | Sweden |  |  |
| war2 | EU | PL | Poland | war3 |  |
| war3 | null | PL | Poland (2) |  |  |
| rig1 | EU | LV | Latvia |  | distanceFactor=1.2 |
| mos4 | EU | RU | Russia, Мск |  |  |
| nsb1 | EU | RU | Russia, Нск |  |  |
| seat3 | NA | US | USA, Seattle |  |  |
| los2 | NA | US | USA, Los Angeles | los3 |  |
| los3 | null | US | USA, Los Angeles (2) |  |  |
| chic2 | NA | US | USA, Chicago | chic3 |  |
| chic3 | null | US | USA, Chicago (2) |  |  |
| dal2 | NA | US | USA, Dallas | dal3 |  |
| dal3 | null | US | USA, Dallas (2) |  |  |
| new1 | NA | US | USA, New York | new2 |  |
| new2 | null | US | USA, New York (2) |  |  |
| atl1 | NA | US | USA, Atlanta |  |  |
| miam1 | NA | US | USA, Miami |  |  |
| sanp3 | SA | BR | Brazil |  |  |
| tel3 | AS | IL | Israel |  |  |
| mum2 | AS | IN | India |  |  |
| hong5 | AS | CN | China |  | distanceFactor=2, cnDistanceFactor=1 |
| sing2 | AS | SG | Singapore | sing3 |  |
| sing3 | null | SG | Singapore (2) |  |  |
| tok2 | AS | JP | Japan | tok3,tok4 |  |
| tok3 | null | JP | Japan (2) |  |  |
| tok4 | null | JP | Japan (3) |  |  |
| seo5 | AS | KR | Korea | seo2,seo3 |  |
| seo2 | null | KR | Korea (2) |  |  |
| seo3 | null | KR | Korea (3) |  |  |
| syd2 | AU | AU | Australia |  |  |
| joh2 | AF | ZA | South Africa |  |  |
| tor1 | NA | CA | Canada | tor2 |  |
| tor2 | null | CA | Canada (2) |  |  |
| sant1 | SA | CL | Chile |  |  |

Notes:
- `continent:null` nodes appear as extra instances and are not rendered as selectable radio options by `ServerSelectDialog` (`w.role=="game"&&w.continent==g&&vt.i112(v)`). `STATIC_VERIFIED`.
- Hostnames are not explicitly listed as strings in game node objects; URL builders derive from node id: `fe.g307(t)=>t+"."+fe.g306()`, `fe.g306()=>production?"minesweeper.online":"localhost"`. `STATIC_VERIFIED`.

---

## 2. Region → game node → instance mapping

### 2.1 Region grouping (`STATIC_VERIFIED`)

`ServerSelectDialog.render` uses fixed continent order: `["EU","AS","NA","SA","AU","AF"]` and groups game nodes where `w.role=="game" && w.continent==g && vt.i112(v)`. Continent labels come from i18n keys `continent_{{g}}`.

### 2.2 Instance model (`STATIC_VERIFIED`)

- `vt.g181(t)` returns actual connection node: `let s=[t,...fe.a93[Ee.e61][t].extraInstances??[]].filter(r=>this.i112(r)); return s[u.u25.id%s.length]`.
- `vt.i112(t)` returns `!u.m45.includes(t)`.
- `u.m45` is set from authorize payload: `this.m45=t.maintenanceFor??[]` in `u.a62`.

Interpretation constrained by evidence:
- Extra instances are listed under a primary game node via `extraInstances`. They are game-role nodes in same topology, often named `(2)/(3)` with `continent:null`. `STATIC_VERIFIED`.
- `g181` selects among primary + extra instances by user ID modulo. This is instance selection/load distribution, not user-visible separate region selection. `STATIC_VERIFIED`.
- Exclusion is driven by `maintenanceFor` from authorization data, not by client-side probing result. `STATIC_VERIFIED`.
- No evidence that `continent:null` instances are independently user-selectable. `STATIC_VERIFIED`.

---

## 3. "_best" selection algorithm

### 3.1 Storage and initialization (`STATIC_VERIFIED`)

- `vt.s157` is stored selection (`_best` or node id), loaded by `U.g169("server","_best")`.
- `vt.i25(t)` initializes:
  - If mobile app user-agent special case `A.i160(navigator.userAgent)`: sets `_best`, `r206="chic2"`, callback immediately.
  - Validates stored server: if not `_best` and node missing/not game continent/not allowed by `i112`, resets to `_best`.
  - If explicit server: computes actual instance `g181(selected)` and probes via `p56(actual,true)`.
  - If `_best`: gets ranked candidates `g185()`; if any, probes candidates sequentially with 5s stagger: `setTimeout(this.p56(this.g181(s[r].name)), r*5000)`. If none, opens `ServerSelectDialog` (`s159()`).

### 3.2 Candidate ranking (`STATIC_VERIFIED`)

`vt.g185()`:
- Requires `u.g167` (geolocation) from authorize payload; returns `null` if absent.
- Builds candidates from `fe.a93[Ee.e61]` where `role=="game" && continent && i112(t)`.
- Distance: haversine `g186(lat1,lon1,lat2,lon2,factor)` with Earth radius 6371km, factor default 1.
- Uses `cnDistanceFactor` when `["CN","HK"].includes(u.g168)`.
- Sorts ascending distance; ties randomized (`Math.random()<.5?1:-1`).
- Caches in `s158`.

### 3.3 Probe/fallback decision (`STATIC_VERIFIED`)

`vt.p56(t,s=!1)`:
- If active server already chosen (`r206`), no-op.
- Sets loading UI: `"loading_game_server"` with node name.
- Calls `ps.h39(t, success, error)`.
- Success: if no `r206`, set `r206=t`, call init callback `o29()`.
- Error: only if `s==true` (explicit selected server path / forced fallback mode) calls `s159()` which opens `ServerSelectDialog` in blocking mode.

For `_best`, probes are scheduled for ranked list every 5s; first successful response sets `r206` and triggers init. Later probes become no-op because `r206` already set. There is no explicit "all failed" handler visible in `_best` stagger loop; failure callback passed as `undefined` except explicit mode. `STATIC_VERIFIED` for observed code; completeness of failure behavior is `UNKNOWN`.

---

## 4. Ping measurement algorithm

### 4.1 Measurement (`STATIC_VERIFIED`)

`ps.h39(t,s=null,r=null)`:
- `n = fe.g309(t) + "/ping"`; `g309` builds `https://{node}.minesweeper.online` in production, `http://{node}.minesweeper.online` in development.
- `jQuery.ajax({url:n, timeout:6000, success:..., error:...})`.
- Success only when body strictly `"OK"`: computes RTT `now-start`, calls `s191`.
- Any non-`"OK"` success or ajax error calls `e39`.

`ps.s191`:
- `a=Math.max(1,ms)`.
- If previous cached value exists and new `a>old`, smooths: `a=round((a+old)/2)`.
- Stores `l62[t]=a`.
- Updates `.ping-{t}` with `min(999,a)`, `.ping-full-{t}` with full ms.
- Invokes success callback with smoothed value.

`ps.e39`:
- Sets UI to `??` / `settings_ping_error`.
- Invokes error callback.

### 4.2 Dialog behavior (`STATIC_VERIFIED`)

- On dialog open, `p55()` schedules pings: if best-ranked list available, pings `g185()` nodes in order every 100ms; else iterates all game nodes with continent and allowed by `i112`, every 100ms.
- Manual refresh button calls `u94()` which resets labels to loading and re-runs `p55()`.
- Ping cache is in-memory (`ps.l62`), keyed by node id; no persistence evidence.

---

## 5. WebSocket connection lifecycle

### 5.1 URL and transport (`STATIC_VERIFIED`)

`fe.g310(t)`: production `wss://{t}.minesweeper.online`, development `ws://{t}.minesweeper.online`.

`js.c176(t)` creates Socket.IO connection:
- `path:"/mine-websocket"`
- `auth: a => a({ticket:u.t56, session:u.s149})`
- `forceNew:true`
- `reconnectionDelay:1000`
- `reconnectionDelayMax: t==vt.g183()?2000:5000`
- Browser default: `transports:["websocket"], upgrade:false`; special mobile app UA uses polling.

### 5.2 Connection manager (`STATIC_VERIFIED`)

Class around `js.c174/c176/s165/e46/...` (minified static class, `assets/index-1064.js` char ~1195359+):
- `c174(node, cb)`: ensures connection authorized, queues callback; for special UA and non-null node it may callback immediately; null node becomes `fe.g302(u.u25.id)`.
- `c176(node)`: creates socket, wires `connect`, `disconnect`, `connect_error`, `authorized`, `session_revoked`, `server_error`, `response`.
- `s165(node, controller, req, handler)`: queue/send request; if connected+authorized send now via `e46`, else queue until authorized.
- `e46`: emits `"request"` as `[controller, req, callbackId, 1064]`.
- `authorized`: updates ticket `u.u99(a)`, marks authorized, flushes queued callbacks/requests, starts ping interval for selected game server only.
- `session_revoked`: if revoked session is current session and reason != 1, disconnect all sockets, clear queues/state, remove local session storage key, call `s162()` reload.
- `SESSION_CLOSED`/`SESSION_INVALID` connect errors trigger disconnect and `s162()` reload.
- `i115()`: periodic cleanup; for game-role nodes, disconnects idle game sockets after 1h with no pending requests.

### 5.3 Game server selection timing (`STATIC_VERIFIED`)

`Wm.r190()` calls `vt.i25(...)` during app init. On success, if `!vt.g183()` it reloads page; else connects `js.c174(vt.g183(), ...)` (selected game server), then connects main server `js.c174(null,...)` where null resolves to `fe.g302(u.u25.id)`. After main ready it initializes app.

`vt.g183()` is the active/confirmed game node (`r206`), set only on successful `ps.h39` ping callback.

### 5.4 Is game WS the only selected-server-dependent connection? (`STATIC_VERIFIED`)

No.
- Selected game server node is used for game connection and game-role requests: `NewGameWS/JoinGameWS` sent as `y.r188(selectedGameServer, ...)`; ongoing game actions use `m.s123/this.s123/t.server` (game server associated with game state). Examples: `ObserveDuelWS`, `GetWatchersWS`, `RequestHintWS`, `ToggleHintWS`, `ReportFailWS`, `GameClickWS`.
- Non-game roles use fixed/resolved role endpoints: `y.g187` maps `main->fe.g302(u.u25.id)`, `watcher->watcher1`, `hint->fe.g304(u.u25.id)`, `chat->chat1`, `game->""` (special; actual game server passed explicitly by caller).
- `js.c174("chat1",...)` is also started after init in production/browser path.

---

## 6. Server change lifecycle

### 6.1 UI action (`STATIC_VERIFIED`)

`ServerSelectDialog.p43()`:
- Reads selected radio `name=server`, value `_best` or node id.
- Calls `vt.s160(t)` which does `U.s152("server",t)` (local storage).
- Calls `q.n38("/")` which assigns `window.location.assign` to home URL.

No RPC/request in this handler. No in-place reconnect logic. Behavior is local preference + navigation/reload to home. `STATIC_VERIFIED`.

### 6.2 "_best" timing (`STATIC_VERIFIED`)

- Best candidate list computed from geo at `vt.g185()` (lazy, cached in `s158`).
- Initial app load with `_best`: `vt.i25` probes ranked candidates with 5s stagger until one succeeds.
- Dialog ping list: on open/refresh, pings displayed servers every 100ms for UI latency display; this is separate from selection decision except user manually choosing a node. Selection itself still just stores preference and navigates home.

### 6.3 Effect on active game/session (`STATIC_VERIFIED` / `UNKNOWN`)

- Changing server navigates to `/` (`q.n38("/")`). This unloads current page context; existing WS connections are page-scoped and will be dropped by browser navigation. `STATIC_VERIFIED`.
- No explicit server-change RPC observed in dialog handler. `STATIC_VERIFIED`.
- Impact on in-progress game/session continuity across servers is `UNKNOWN` (no protocol evidence proving transfer/restore semantics).

---

## 7. Role → endpoint mapping

### 7.1 Role resolution (`STATIC_VERIFIED`)

`y.g187(role)`:
- `main` -> `fe.g302(u.u25.id)` => dev `main1`, prod `main${1 + userId%10}`
- `watcher` -> `"watcher1"`
- `hint` -> `fe.g304(u.u25.id)` => dev `hint1`, prod `hint${1 + userId%4}`
- `game` -> `""` (caller must provide explicit server node)
- `chat` -> `"chat1"`

Additional endpoint helpers in `fe`: `g303` assist `assist${1+rand%10}` (dev `assist1`), but `g187` has no assist/chatty watcher mapping; assist usage is `UNKNOWN` from this trace.

### 7.2 Node inventory vs user-selectable servers (`STATIC_VERIFIED`)

Topology contains many role nodes (main/assist/http/worker/watcher/chat/hint/factory/command/game). User-facing server selection dialog only enumerates game nodes with `continent` set. Therefore role topology nodes are not equivalent to user-selectable game regions.

### 7.3 Endpoint URL construction (`STATIC_VERIFIED`)

- WS: `wss://{node}.minesweeper.online/mine-websocket` by Socket.IO client using `fe.g310(node)` and `path:"/mine-websocket"`.
- Ping: `https://{node}.minesweeper.online/ping` by `fe.g309(node)+"/ping"`.

No evidence for separate per-role hostnames beyond node-id subdomain pattern. `STATIC_VERIFIED` for pattern; any exception is `UNKNOWN`.

---

## 8. Authentication/session relationship

### 8.1 WS auth payload (`STATIC_VERIFIED`)

Socket.IO connect auth sends `{ticket:u.t56, session:u.s149}`. On `authorized`, client updates ticket via `u.u99(a)`. Session/ticket are obtained from authorize/bootstrap flow (`u.a62` parses auth response; sets `session`, `user`, etc.).

### 8.2 Session revocation/invalidity (`STATIC_VERIFIED`)

- `session_revoked` with current session and reason != 1: clears all sockets/queues, removes local session key, reloads.
- Connect error `SESSION_CLOSED` or `SESSION_INVALID`: disconnect socket, reload.

### 8.3 Server selection coupling (`UNKNOWN` / partial)

- `server` preference is stored locally (`U.s152("server",...)`) and used to pick game node. `STATIC_VERIFIED`.
- Game WS connects to selected node with same `ticket/session` auth payload shape. `STATIC_VERIFIED`.
- Whether session/ticket are bound to a specific game node, region, or role endpoint is `UNKNOWN`.
- Whether changing selected server before/after login invalidates session or requires reauth is `UNKNOWN`.
- `maintenanceFor` from authorize affects `vt.i112` exclusion; this links server availability to auth payload, but semantics are server-side. `STATIC_VERIFIED` for client effect, `UNKNOWN` for backend contract.

---

## 9. Unknowns / gaps

1. `UNKNOWN`: Backend contract for `/ping` beyond body `"OK"` and 6s timeout behavior.
2. `UNKNOWN`: Full failure behavior when all `_best` probes fail during initial load (no explicit final fallback branch in stagger loop).
3. `UNKNOWN`: Meaning of `useCache`, `port`, and other topology fields for runtime routing.
4. `UNKNOWN`: Whether any server change requires server-side RPC; dialog only does local storage + navigate.
5. `UNKNOWN`: Session/ticket portability across game nodes/roles; no evidence to claim portable or non-portable.
6. `UNKNOWN`: Whether `extraInstances` can be unhealthy independently and how `maintenanceFor` interacts with them.
7. `UNKNOWN`: Role coverage for assist/http/worker/factory/command in actual client runtime beyond topology presence.
8. `UNKNOWN`: `/servers` page behavior (route exists in SPA routes; implementation not traced in this pass).
9. `UNKNOWN`: Source of `u.g167/u.g168` geolocation fields (from authorize payload; backend method unknown).

---

## 10. SDK redesign implications (evidence-based)

1. **Separate models**: user-facing selectable game regions/nodes (`role=="game" && continent!=null`) vs connection instances (`extraInstances`, `continent==null`) vs role endpoints (`main/assist/hint/chat/...`). Current v1 conflates role topology with user server selection.
2. **Catalog source**: `fe.a93[Ee.e61]` is a static bundle-embedded catalog in current frontend; not proven dynamic. SDK should treat as static snapshot source unless a dynamic endpoint is verified.
3. **Selection policy**: replicate observed semantics only where verified: local preference `_best`/node id, geo rank with distance factors, ping `GET /ping`, first successful probe wins, instance pick `userId % allowedInstances`.
4. **Connection lifecycle**: selecting server affects game WS endpoint; main/chat/hint/watcher follow role mapping, not selected game region. Server change in web UI is preference+navigation, not in-place RPC.
5. **Safety guards to keep**: do not auto-switch identity-bound roles without evidence; do not claim session portability; do not resend ambiguous state-changing requests; avoid hidden failover on game-role connections.

---

## Evidence index (symbols)

| Area | Symbol / evidence | File |
|---|---|---|
| Catalog | `fe.a93`, `fe.g306/g307/g309/g310`, `fe.g302/g303/g304` | `assets/index-1064.js` |
| Server dialog | `ServerSelectDialog` (`render/p55/u94/p56/p43`) | `assets/index-1064.js` |
| Selection state | `vt.i25/g181/g182/g183/g184/g185/g186/s160/i112/p56/s159` | `assets/index-1064.js` |
| Ping | `ps.h39/s191/e39/g244` | `assets/index-1064.js` |
| WS manager | `js.c174/c176/s165/e46/f58/r209/i114/i115` | `assets/index-1064.js` |
| Request routing | `y.r188/g187` | `assets/index-1064.js` |
| Auth/session fields | `u.a62` sets `m45,g167,g168,s149,t56`; socket auth `{ticket:u.t56,session:u.s149}` | `assets/index-1064.js` |
| Server change navigation | `ServerSelectDialog.p43 -> vt.s160 -> q.n38("/")` | `assets/index-1064.js` |
| SPA route presence | `/servers` | `discovery/spa_routes.json` |
| Snapshot topology | role counts/game nodes | `protocol/websocket/topology.json` |

---

## 6. SDK Endpoint Classification & Session Restoration Matrix (2026 audit)

### 6.1 Endpoint-role classification

| Group | Endpoint(s) | SDK resolver/source | Server context | Evidence/status |
|---|---|---|---|---|
| Global HTTP bootstrap | `GET {config.base_url}/authorize?{s,d,f}` | `transport/http.HttpBootstrapClient.authorize()`, `config.base_url` | Global bootstrap/auth; SDK uses configured base URL, not game node | STATIC_VERIFIED endpoint exists; whether backend is global vs region-specific UNKNOWN |
| Global/default HTTP ping | `GET {config.base_url}/ping` when host omitted | `HttpBootstrapClient.ping(host=None)` | Default/global base URL | Code path exists; backend role semantics UNKNOWN |
| Node HTTP ping probe | `GET {scheme}://{host}/ping` | `GameServerNode.ping_url`, `probe_http_ping()`, `HttpBootstrapClient.ping(host=...)` | Node-specific probe target | STATIC_VERIFIED for frontend `ps.h39` game ping behavior |
| Authentication WS RPC | `SignInWS`, `User2faWS` | controller metadata role `main`; `client._send_main_auth_rpc()` | Main role WS endpoint (`main1+(userId%10)`, dev `main1`) | STATIC_VERIFIED |
| Role WS endpoints | `ws(s)://{node-host}{ws_path}/?EIO=4&transport=websocket` | `RoleEndpointResolver.resolve()` + `RoleManager.connect_role()` + `RoleConnection` | main/hint/chat/watcher deterministic; game explicit selected/resolved node | STATIC_VERIFIED for main/hint/chat/watcher/game; assist/factory/http/worker/command runtime routing UNKNOWN |
| RPC endpoints | Socket.IO `request` controllers (250 in `protocol/controllers/*.json`) | `ControllerRegistry`, `RPCDispatcher.call()`, `client.call_rpc()` | Controller metadata `role` selects role connection; no per-domain URL override | STATIC_VERIFIED metadata; no HTTP RPC transport in SDK |
| Game-server-specific HTTP | none identified | N/A | N/A | UNKNOWN / no evidence in current SDK/protocol artifacts |

### 6.2 Session restoration / server context matrix

| Case | Observed SDK behavior (code) | Status | Notes / missing evidence |
|---|---|---|---|
| Session file has server metadata | Session file schema stores only `device_id`,`session_token`; no server metadata parsed | UNSUPPORTED (by current session schema) | `auth/persistence.py` rejects/ignores no server fields; adding fields would need format/version decision |
| Session file has no server metadata | Supported: `from_session_file()` restores auth via `/authorize`; server preference comes from config/persisted preference store or explicit arg | SUPPORTED | No server guessing; game context applied only when requested/resolvable |
| Explicit server override when restore | `from_session_file(..., game_server=..., apply_server=...)` sets preference before restore, resolves after restore when user_id known, optional connect role | SUPPORTED (controlled) | No session portability claim; apply failure emits `server_selection_apply_failed` |
| Restore without server override | Restores auth only; existing server preference/persisted preference remains | SUPPORTED | Does not mutate session file |
| Selected server unavailable / probe fails | `ServerSelectionPolicy.select_manual_or_preferred()` returns `fallback_required=True`, `selected_node=None` on probe failure; no implicit switch | SUPPORTED | Caller decides; no auto failover |
| Server apply/reinitialization fails | `set_game_server(apply=True)` catches connect failure, sets `_server_preference_needs_apply=True`, dispatches `server_selection_apply_failed` with `session_portability="UNKNOWN"`, re-raises | SUPPORTED (safety) | Does not clear credentials/session |
| Pending 2FA state | 2FA challenge is in-memory in auth manager; server reinit closes role connections but does not clear auth state/challenge by design; no auto-resubmit | UNKNOWN/PARTIAL | Needs targeted regression proving challenge object preserved across controlled reinit/apply failure; session portability UNKNOWN |
| Session portability between game servers | Not assumed; controlled reinit only | UNKNOWN | Requires live protocol/backend evidence before claiming portability |

### 6.3 Evidence gaps

- Live confirmation of session/ticket validity across game nodes after controlled reinit.
- Backend contract for `maintenanceFor`, `useCache`, `/servers`, per-port semantics.
- Any game-server-specific HTTP endpoints outside `/ping` probes.
- Full all-probes-failed behavior in official frontend for `_best`.
