# CLI Capability Matrix (M25 Audit)

Audit date: 2025-12-05 (local workspace)  
Scope: official `msw-sdk` CLI (`src/minesweeper_sdk/cli/main.py`) vs public SDK surface (`src/minesweeper_sdk/__init__.py`, domain/client APIs, `docs/API_REFERENCE.md`).  
Method: source-code inspection only. No live login/account/network operations.

## Legend
- `CLI_EXISTING`: exposed by current `msw-sdk` command tree.
- `CLI_CANDIDATE`: technically suitable for CLI (usually read-only/explicit) but not exposed.
- `PYTHON_API_ONLY`: useful public SDK API; keep Python-first for now.
- `UNSAFE_OR_REQUIRES_CONFIRMATION`: state-changing/sensitive/side-effectful; do not expose by default.
- `INTERNAL_OR_UNSTABLE`: low-level/internal/unstable contract or not a user CLI capability.

## 1) Current `msw-sdk` coverage (verified)

| Command | SDK path used | Classification | Safety | Notes |
|---|---|---|---|---|
| `msw-sdk --help/--version` | CLI only / `__version__` | CLI_EXISTING | local/read-only | No-arg prints help (exit 0); `--json` no-command returns structured usage error. |
| `msw-sdk auth login` | `MinesweeperClient`, `client.authorize()`, `client.auth.login()`, `client.auth.complete_2fa()`, optional `client.auth.save_session()` | CLI_EXISTING | sensitive/network, explicit opt-in writes | Prompts hidden password by default; `--password-stdin`/`--otp-code` explicit; saves only with `--save-session`. |
| `msw-sdk auth status` | local: session file metadata; `--live`: `MinesweeperClient.from_session_file()`, `connect_role()`, `get_session_info()` | CLI_EXISTING | read-only (local default) / network when `--live` | No network unless `--live`. |
| `msw-sdk auth logout` | `MinesweeperClient.from_session_file()`, `connect_role("main")`, `client.auth.logout()`, optional local file delete | CLI_EXISTING | sensitive/network + explicit local delete | Deletes local file only with `--delete-session-file`. |
| `msw-sdk session save` | `load_session_file()`, `save_session_file()` | CLI_EXISTING | local file op, explicit | Validates source; no overwrite unless `--overwrite-session`; SDK enforces 0600. |
| `msw-sdk session restore` | `MinesweeperClient.from_session_file()`, optional `connect_role()` | CLI_EXISTING | network/auth verification | Explicit restore only. |
| `msw-sdk session inspect` | local metadata; `--live` restore/connect/get_session_info | CLI_EXISTING | local default / network when `--live` | Never prints token value. |
| `msw-sdk profile [show]` | `client.player.get_profile()` (+ session restore for identity) | CLI_EXISTING | read-only network | Identity priority: `--user-id` > `--session-file` > default session file. |
| `msw-sdk profile inventory` | `client.equipment.get_user_items()` (+ session identity) | CLI_EXISTING | read-only network | No anonymous userId=0 guess when identity missing; errors clearly. |
| `msw-sdk profile equipment` | `client.equipment.get_equipment_data()` | CLI_EXISTING | read-only network, session-scoped behavior | Uses explicit/default session source. |
| `msw-sdk profile talents` | `client.equipment.get_talents_data()` | CLI_EXISTING | read-only network | Uses explicit/default session source. |

## 2) Public SDK capability audit

| API/capability | Current CLI coverage | Safety classification | Dependencies | CLI suitability | Recommendation | Rationale (code evidence) |
|---|---|---|---|---|---|---|
| `MinesweeperClient()` / context manager / `close()` | indirect only | INTERNAL_OR_UNSTABLE (as command surface) | none | low | PYTHON_API_ONLY | Lifecycle primitives; CLI already manages internally. |
| `MinesweeperClient.from_session_file(...)` | used by auth/session/profile flows | sensitive/read+network when invoked | session file, auth restore | medium | keep internal; maybe expose only via explicit commands | Already exposed through safe explicit commands; raw constructor-kwargs surface is broad. |
| `client.authorize()` | used by login/connect flows | network/stateful auth bootstrap | HTTP session | low | PYTHON_API_ONLY | Low-level; no standalone user value over existing commands. |
| `client.connect(...)` | not exposed | network/stateful | auth + role connect + optional server selection | low | PYTHON_API_ONLY | Convenience wrapper; overlaps `session restore`/future commands but mixes concerns. |
| `client.connect_role(...)` | indirect | network/stateful | auth state/role sockets | low | PYTHON_API_ONLY | Transport/session plumbing. |
| `client.call_rpc(...)` | not exposed | UNSAFE_OR_REQUIRES_CONFIRMATION by default | controller registry/safety gates | very low (generic) | do not expose generically | Powerful raw RPC bypasses curated UX; safety depends on controller. Could be future hidden debug tool only with strict allowlist + confirmation. |
| `client.refresh_client_version()` / version properties | not exposed | read-only network (homepage) | HTTP | medium | CLI_CANDIDATE (`client info/version --refresh`) | Useful diagnostics; no account/session mutation. |
| `client.capabilities`, `connection_status`, `diagnostics` | not exposed | read-only local | loaded registries/runtime state | high | CLI_CANDIDATE (`client info`/`diag`) | Safe observability; good for support/debug. |
| `client.game_server_catalog`, `role_endpoint_resolver`, `server_selection_policy`, `server_*` props | not exposed | read-only local | local catalog/config | medium | CLI_CANDIDATE (`servers list/info`) | Pure metadata inspection. |
| `client.select_server(...)` / `servers.select_best()` | not exposed | network probes/read-only decision (no session mutation) | ping probes | medium | CLI_CANDIDATE (explicit) | Probes external endpoints (`/ping`) but no account state change. |
| `client.set_game_server(...)` | not exposed | local config + optional controlled reinit | may affect role connection/cache | caution | UNSAFE_OR_REQUIRES_CONFIRMATION / PYTHON_API_ONLY initially | Can reinit role context and mutate preference file when persist enabled. |
| `client.reinitialize_server_context(...)` | not exposed | state-changing runtime behavior | active sockets/cache | unsafe | UNSAFE_OR_REQUIRES_CONFIRMATION | Closes role connections / clears cache. |
| `client.failover_role()` / `servers.failover()` | not exposed | runtime control (currently no-op/disallowed auto-failover) | role state | low | PYTHON_API_ONLY | Compatibility shim; not useful CLI action. |
| `auth.is_authenticated/get_session_info/get_pending_2fa_challenge/get_pending_post_2fa_authorization` | partially (status/inspect/login flows) | read-only local/sensitive metadata | in-memory auth state | medium | CLI_CANDIDATE (redacted status fields only) | Valuable for debugging auth/2FA recovery but must stay redacted. |
| `auth.save_session()` / persistence `save_session_file/load_session_file` | save/inspect commands | local sensitive file handling | filesystem | existing/candidate | keep explicit only | Correct explicit model already present. |
| `auth.restore_session()` | restore/status --live/profile | network/auth | session file + HTTP | existing | existing | Must remain explicit. |
| `auth.login()` / `complete_2fa()` / `resend_2fa()` | login only (complete handled; resend not exposed) | sensitive network | credentials/OTP challenge | partial candidate | resend_2fa: UNSAFE_OR_REQUIRES_CONFIRMATION | `resend_2fa` triggers server-side OTP resend; should require explicit command/confirmation/rate-limit awareness. |
| `auth.retry_post_2fa_authorization()` / `abort_post_2fa_authorization()` | not exposed | sensitive/auth recovery | pending post-2FA state | medium | CLI_CANDIDATE (explicit, guarded) | Recovery-only; no OTP resend, but still sensitive auth flow. Needs careful UX/state visibility. |
| `auth.refresh()` | not exposed | network auth mutation/refresh | active session token | medium | CLI_CANDIDATE (explicit) | Useful but mutates session ticket state; explicit command only. |
| `auth.logout()` | exposed | sensitive network + local wipe | session/auth state | existing | existing | Correct explicit boundary. |
| `PlayerService.search/get_profile/get_profiles/compare` / `client.search_players/get_player_profile(s)` | profile show only; legacy CLI has search/profile | read-only network/local compare | public profile endpoints | high | CLI_CANDIDATE (next: `players search`, `player profile`) | Read-only, useful, already SDK-stable; easy to JSON-shape. |
| `AccountService.get_entitlements()` | not exposed | read-only local | in-memory session | medium | CLI_CANDIDATE (`account entitlements`) | Non-secret local snapshot. |
| `AccountService.get_user_info()` | not exposed | read-only network (session/user id dependent) | RPC/auth | medium | CLI_CANDIDATE | Useful account/profile read; schema partly flexible. |
| `AccountService.get_sessions()` | not exposed | sensitive read (account sessions) network | authenticated session | medium | CLI_CANDIDATE (careful redaction review) | Reveals session records/IP/device metadata; read-only but sensitive. |
| `AccountService.get_wallet_data()` | not exposed | read-only network, account-scoped | authenticated session | medium | CLI_CANDIDATE | Sensitive-ish financial data but read-only. |
| `LeaderboardsService.get_players_online_count/map/servers_stats/check_maintenance/...` | not exposed (legacy CLI exposes only online count) | read-only network | public RPC/table endpoints | high | CLI_CANDIDATE | Safe read-only status/leaderboards/maintenance info. |
| `LeaderboardsService.fetch_*_table` family | not exposed | read-only network | table pagination params | medium | CLI_CANDIDATE (selected) | Good for automation; need stable pagination UX. |
| `GameplayService.get_difficulty/get_mines_limit` | not exposed | read-only network | RPC | medium | CLI_CANDIDATE | Pure calculation/metadata reads. |
| `MultiplayerService.get_*` (pvp/duel/lobby/game) | not exposed | read-only network | RPC; some session-scoped | medium | CLI_CANDIDATE | Read-only but mixed public/session scope. |
| `MarketplaceService.get_market_price/get_estimated_price/get_items_price/get_economy_data/fetch_trades/fetch_exchanges/get_*_detail/check_*` | not exposed | mostly read-only network; `get_trade_detail(visit=True)` has side-effect risk | RPC | mixed | read-only subset CLI_CANDIDATE; `visit=True` UNSAFE_OR_REQUIRES_CONFIRMATION | `GetTradeDetailDataWS` takes `tradeDetailVisit`; semantics may record visit/side effect. |
| `MarketplaceService` (no buy/sell/create/cancel methods in SDK) | n/a | n/a | n/a | n/a | keep out | Public SDK currently exposes read-only marketplace methods only. |
| `EventsService.get_event_shop_data/get_all_events/get_convert_log` | not exposed | read-only network | RPC | medium | CLI_CANDIDATE | Read-only. |
| `QuestsService.get_quests/fetch_quest_table` | not exposed | read-only network/session scoped | RPC | medium | CLI_CANDIDATE | Read-only. |
| `ArenaService.check_active_arena/fetch_* /get_arena_data/get_arena_detail` | not exposed | read-only network | RPC | medium | CLI_CANDIDATE | Read-only. |
| `ChampionshipService.get_all_championships/get_champ_arena_data/check_champ_reward` | not exposed | read-only network (reward check semantics should be confirmed) | RPC | caution | `check_champ_reward` UNSAFE_OR_REQUIRES_CONFIRMATION; others CLI_CANDIDATE | "Check" endpoints may still trigger server-side state in some systems; no evidence of mutation here, but treat cautiously. |
| `ShopService.get_shop_data/check_special_offers` | not exposed | read-only network | RPC | medium | CLI_CANDIDATE / confirm check endpoint | No buy methods; read-only likely. |
| `HelpService.get_help_page/get_guides` | not exposed | read-only network/public | RPC | low-medium | CLI_CANDIDATE | Useful but niche. |
| `ChatService.get_contacts()` | not exposed | read-only network but chat-scope side effects possible (connect role/chat events) | chat role RPC/events | caution | PYTHON_API_ONLY for now | Opens/uses chat role semantics; better in Python or dedicated explicit command later. |
| `client.on_event()` / `client.events.*` subscribe/stream/typed | not exposed | local subscription; network only if already connected | websocket event dispatcher | low-medium | PYTHON_API_ONLY (except maybe future `events monitor` with strict limits) | Streaming/async lifecycle awkward for simple CLI; legacy has limited monitor command. |
| Event model parsing/registries (`parse_push_event`, registries, metadata) | not exposed | local | local catalogs | low | PYTHON_API_ONLY / INTERNAL | Developer APIs. |
| `stats.parse_* / compare_players` pure helpers | not exposed | local pure | profile data | low | PYTHON_API_ONLY | Better as library helpers; CLI could later add compare command. |
| `equipment_codec` decode/resolve helpers | not exposed | local pure, static-observed evidence | local catalog/codecs | medium | CLI_CANDIDATE (`profile decode-item`/debug) | Useful for name-first/profile diagnostics; must preserve "observed/not runtime-verified" labels. |
| `profile_metadata` catalog/resolve helpers | not exposed | local pure, static-observed evidence | bundled catalog | medium | CLI_CANDIDATE (`metadata resolve`) | Supports name-first rendering and provenance inspection. |
| `profile_integration.integrate_profile_data` | not exposed | local pure composition | multiple snapshots | medium | CLI_CANDIDATE later (`profile show --integrated`) | Good for name-first grouped profile; needs careful output contract. |
| `evidence_pipeline` import/redact/schema/compare | not exposed | local file processing (sensitive redaction domain) | local fixtures/schemas | medium | CLI_CANDIDATE (separate `evidence` group) | Valuable but specialized; keep isolated from default user CLI. |
| Low-level transport/RPC/protocol internals (`SocketIOWebSocketTransport`, registries, validators, request tracker) | not exposed | internal | internal | none | INTERNAL_OR_UNSTABLE | Not public CLI product surface. |

## 3) Safety boundary summary

### Read-only (safe CLI candidates by default, explicit network)
- Public/player/leaderboards/gameplay/arena/quests/events/championship/help/shop read APIs.
- Account/equipment reads when authenticated session explicitly provided/available.
- Local-only metadata/catalog decode/evidence tools.

### Network operations (but read-only)
Most domain `get_*/fetch_*` methods call RPC over websocket and require auth/connect context. CLI must make network explicit in command semantics and docs.

### State-changing / runtime-mutating
- `auth.login/complete_2fa/resend_2fa/refresh/logout/restore_session` (auth/session state; some network side effects).
- `set_game_server(apply/persist)`, `reinitialize_server_context`, `connect_role/connect` (runtime connection/prefs/cache side effects).
- `save_session_file` / session save / delete-session-file (local file mutation, explicit only).
- `get_trade_detail(..., visit=True)` potential server-side visit tracking (treat as side-effectful until proven otherwise).

### Sensitive/account-management
- Login, OTP, 2FA resend/complete, session restore/save/logout/delete, session/account/wallet endpoints, post-2FA recovery.

### Trading/market side effects
- Current public SDK exposes read-only market APIs only; **no buy/sell/cancel/create trade commands exist**. Do not invent. Any future trade mutation commands require separate milestone + permission gate + explicit confirmation.

## 4) Notable gaps / product risks

1. **Name-first profile UX gap (high)**: `msw-sdk profile show` currently renders raw structure (ids/field names) and is not human/game-friendly; it does not resolve equipment/gem/resource/mastery/rarity names. This conflicts with requested name-first UX.
2. **Profile coverage gap**: CLI exposes only show/inventory/equipment/talents; no integrated profile, no account summary, no wallet/sessions, no metadata resolution.
3. **Read-only SDK coverage gap**: many safe read APIs (players search/profile compare, leaderboards, servers catalog/probe, account entitlements, gameplay/market/public info) have no CLI.
4. **Command architecture gap**: `main.py` is monolithic; adding domains will increase complexity without command registry/helpers.
5. **JSON contract gap for humans vs machines**: human output is generic formatter; name-first grouped view needs deliberate presentation layer while JSON keeps raw IDs/provenance.
6. **Legacy vs official CLI overlap**: legacy `minesweeper_sdk.__main__` supports `players/player/leaderboards/events` but with different output/contract than `msw-sdk`; migration story is undocumented.

## 5) Recommended next milestones (narrow)

- **M26 (recommended): Profile Name-First Presentation (read-only).** Add presentation layer for `profile show` (and optionally `inventory`) using existing local metadata/codec integration; group sections (stats/equipment/mastery/streaks/arena/league/season/resources) when data exists; show resolved names + quantities + meaningful attributes; unknowns as `Unknown <kind> (ID: ...)`; keep raw IDs/provenance in JSON. No new network endpoints unless already used.
- **M27:** CLI architecture refactor for command modules/registry (no behavior change) before broadening surface.
- **M28:** Safe read-only commands: `players search`, `player profile` (or merge into profile namespace), `leaderboards online`, `servers list/probe` (explicit network).
- **M29+:** Sensitive account diagnostics (`account entitlements/user-info/sessions/wallet`) with redaction review; evidence/metadata debug subcommands.

No state-changing/trading commands in default CLI roadmap without explicit confirmation gates.
