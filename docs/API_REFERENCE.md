# API Reference (`minesweeper-sdk`)

## `MinesweeperClient(config: ClientConfig | None = None)`

- `async classmethod from_session_file(path, *, config=None, game_server=None, persist_server=None, apply_server=False, user_lat=None, user_lon=None, user_country=None, maintenance_for=None, connect_role=None) -> MinesweeperClient`: Opt-in factory that loads `device_id` and `session_token` via `load_session_file()`, calls `GET /authorize`, and returns an authenticated client without prompting for login/OTP (raises `SessionExpiredError` instead of falling back to guest if expired/revoked). If `game_server` is provided, preference is set safely (resolved after restore when user_id is available); `connect_role` connects a role after restore.

### Core Lifecycle & Metadata
- `capabilities -> CapabilitySummary`: Offline summary of total controllers (`254`, build `1089`), safe public controllers (`99`, `0` `Unknown`), runtime-verified controllers (`74`), events (`47` typed, `9` protocol, `4` synthetic SDK), and session state.
- `connection_status -> ConnectionStatus`: Aggregate `authorized`, `session_active`, and per-role `RoleStatus` (`main`, `chat`, `game`, `watcher`, `hint`).
- `diagnostics -> ClientDiagnostics`: Non-secret runtime observability snapshot (`active_roles`, `reconnect_counts`, `pending_rpc_count`, `event_subscriber_count`, `events_dispatched`, `events_dropped`, `event_overflows`, `profile_cache_size`, `profile_cache_hits`, `profile_cache_misses`).
- `game_server_catalog -> GameServerCatalog`: Selectable game catalog from `fe.a93` topology (production/development), separated from role endpoints.
- `role_endpoint_resolver -> RoleEndpointResolver`: Verified role endpoint mapping (`main/hint/chat/watcher/game`); unknown roles return explicit `UNKNOWN`.
- `server_selection_policy -> ServerSelectionPolicy`: Frontend-aligned game selection (`best/_best`, manual, preferred), `/ping` probes, instance resolution.
- `server_preference -> str`: Current game server preference (`_best` or selectable node id).
- `selected_game_server -> str | None` / `resolved_game_instance -> str | None`: Selected parent game node and resolved actual instance.
- `async select_server(role="game", *, current_node=None, user_lat=None, user_lon=None, user_country=None, maintenance_for=None) -> ServerSelectionDecision`: Select game server by policy. For non-game roles returns resolved endpoint decision (no user-facing region selection).
- `async set_game_server(server, *, persist=None, apply=False, ...) -> ServerSelectionDecision`: Set preference (`_best` or selectable node), optional persist to preference file, optional controlled reinit.
- `async reinitialize_server_context(role="game", *, reason="...") -> None`: Controlled reinit: closes role connection, clears profile cache, emits `server_selection_changed`. No fake RPC, no credential/session deletion.
- `async failover_role(role="main") -> FailoverResult`: Compatibility shim; automatic failover is disabled in redesign (returns `switched=False` with explicit reason).
- `get_controller(name: str) -> ControllerMetadata`: Look up metadata, schema, and evidence status for any controller.
- `on_event(event_name: str, handler) -> Callable[[], None]`: Register a sync or async event callback; returns an unsubscribe function.
- `configured_client_version -> int`: Caller/configured build version; never auto-overwritten.
- `discovered_client_version -> int | None`: Last homepage-discovered build version.
- `active_client_version -> int`: Build version currently applied to RPC dispatch.
- `async refresh_client_version(*, force: bool = False) -> int`: Resolve public frontend build from `GET {base_url}/` by parsing versioned assets. Prefers `index-{build}.js`; if missing, falls back only to consistent multi-asset versioned evidence (>=2 assets, same build). Single-asset or conflicting evidence is treated as insufficient. Uses cache/single-flight; `force=True` bypasses cache. Auto-updates only when `auto_resolve_client_version=True` and `client_version` is the default. Falls back safely to current/`CLIENT_BUILD_VERSION` (`1089`).
- `OldVersionEvent` handling: on protocol `OldVersionEvent` or matching RPC error, SDK marks version stale, attempts at most one homepage refresh, updates dispatcher/components atomically on change, dispatches `client_version_changed` (`requires_caller_retry=True`), and raises the original `RPCResponseError` with actionable retry guidance. It never auto-retries `SignInWS`, 2FA, or other RPCs. If refresh fails or finds same build, original error is preserved with actionable state.
- `metadata_catalog -> MetadataCatalog`: active profile metadata catalog on the client (defaults to the bundled latest catalog, `en-1089`).
- `async refresh_metadata_catalog(*, locale: str = "en", build: int | None = None, force: bool = False, cache_dir: str | Path | None = None) -> MetadataCatalog`: sync and cache the locale metadata catalog for the active or requested build via `sync_metadata_catalog()`, updating `client.metadata_catalog` when a newer/target catalog is loaded and falling back safely to the bundled catalog if remote sync fails.
- `async authorize()`: Bootstrap an authorized session via `GET /authorize` (requires 7-character `device_id`).
- `client.auth`:
  - `is_authenticated -> bool`: `True` only when a non-guest account session is active.
  - `get_session_info() -> SessionInfo`: Non-secret snapshot (`active`, `authenticated`, `guest`, `user_id`, `username`, `session_id`, `expired`, `revoked`, `is_premium`, `is_pro`, `main_node`, `hint_node`).
  - `save_session(path) -> Path`: Opt-in persistence of authenticated `device_id` and `session_token` with `0o600` permissions (also `save_session_file()` / `load_session_file()`).
  - `async restore_session(path) -> SessionInfo`: Restore an authenticated session from an opt-in session file via `GET /authorize` without guest fallback.
  - `async initialize() -> SessionInfo`: Bootstrap a guest or configured session via `GET /authorize`.
  - `async login(username_or_email, password, *, timeout=None) -> SessionInfo`: Authenticate via `SignInWS`, replace old sockets, and re-authorize via `/authorize` without logging credentials. Raises `TwoFactorRequiredError` if 2FA is required.
  - `async complete_2fa(code, *, challenge=None, timeout=None) -> SessionInfo`: Complete a pending 2FA challenge via `User2faWS` (`action="verify"`), replace old sockets, and re-authorize via `/authorize`. On `RPCTimeoutError`/`ConnectionClosedError`, OTP outcome is ambiguous and SDK does not auto-resubmit OTP; pending challenge remains for same-process recovery. If 2FA credentials are received but post-2FA HTTP `/authorize` fails/times out/is cancelled, SDK keeps redacted in-memory post-2FA authorization recovery state and does not report authenticated success.
  - `async resend_2fa(*, challenge=None, timeout=None) -> TwoFactorChallenge`: Request a 2FA code resend via `User2faWS` (`action="resend"`).
  - `get_pending_2fa_challenge() -> TwoFactorChallenge | None`: Return current in-memory 2FA challenge metadata with redacted token.
  - `get_pending_post_2fa_authorization() -> dict[str, Any] | None`: Return redacted in-memory post-2FA HTTP authorization recovery state (`pending`, `source`, `reason`, non-secret metadata) when credentials were received but `/authorize` outcome is unconfirmed.
  - `async retry_post_2fa_authorization() -> SessionInfo`: Explicitly retry HTTP `/authorize` using pending post-2FA credentials. Does **not** resend/submit `User2faWS` OTP. Clears pending recovery state only on confirmed authorization success.
  - `abort_post_2fa_authorization() -> None`: Explicitly discard pending post-2FA authorization recovery state (in-memory only).
  - `async refresh() -> SessionInfo`: Refresh the active session ticket via `GET /authorize`.
  - `async logout() -> None`: Disconnect all role WebSockets and wipe in-memory session state.
- `async connect(*, role="main", session_file=None, game_server=None, user_lat=None, user_lon=None, user_country=None, maintenance_for=None, persist_server=None, apply_server=False) -> SessionInfo`: Unified one-step bootstrap that optionally sets game server preference, initializes/restores a session, and connects the requested role. Game server selection affects game-role context only; auth endpoint resolution remains role-based/verified.
- `async connect_role(role: str = "main", *, node: str | None = None)`: Open and authorize a WebSocket connection for the given role. Explicit `node` always wins. For `role="game"` with no explicit node, SDK resolves selected game server using preference/policy; if unresolved, it raises `ConfigError` (no guessing).
- `async call_rpc(controller: str, params: Any = None, *, node: str | None = None, expect_response: bool = True, timeout: float | None = None) -> RPCResponse | None`: Validate safety and request schema, apply the `125ms` non-game rate limit, and correlate `ApiEvent`/`SkipEvent` responses. `ClientConfig.request_timeout` is the default for RPC/auth correlation; per-call `timeout` overrides it. On `RPCTimeoutError`/`ConnectionClosedError`, SDK does not auto-failover or resend ambiguous/state-changing requests; it re-raises.
- `async close()`: Idempotently close all role WebSockets, clear profile cache, wipe in-memory session tokens/tickets, and close the HTTP session.

### Player Search, Profiles, Batch Lookup & Comparison
- `async search_players(name: str, *, limit: int = 10, exact: bool = False, timeout: float | None = None) -> list[PlayerSearchResult]`: Search public players via `SearchUserWS` (`role="main"`). Server caps results at 10 without pagination; `limit` slices client-side.
- `async get_player_profile(user_id: int, *, timeout: float | None = None, use_cache: bool = True) -> PlayerProfile | None`: Fetch a public player profile via `GetUserDetailDataWS` (`role="main"`). Returns `None` if no `user` record is returned; optional in-memory TTL cache via `ClientConfig.profile_cache_ttl` (`0.0` disabled by default) and `clear_profile_cache()`. `PlayerProfile` preserves verified fields, `popup_rand_id` when present, unknown top-level/user fields in `extra`, and the full source payload in `raw_payload`.
- `async get_player_profiles(user_ids: Sequence[int], *, max_concurrency: int = 3, timeout: float | None = None, use_cache: bool = True, return_exceptions: bool = False) -> list[PlayerProfile | None | BaseException]`: Batch lookup reusing `get_player_profile()`, preserving input order, deduplicating repeated IDs, bounding concurrency via `asyncio.Semaphore`, and isolating per-query failures.
- `parse_player_statistics(raw: dict | None) -> PlayerStatistics | None`: Normalize `user_stat` (`time_all_ms` in milliseconds), preserving `None` without coercing to `0` and storing unmapped fields in `extra`.
- `parse_season_statistics(raw: dict | None) -> SeasonStatistics | None`: Normalize `season_user_stat`.
- `compare_players(profile_a: PlayerProfile, profile_b: PlayerProfile) -> PlayerComparison`: Deterministically compare verified statistics when both profiles have non-`None` values; record missing fields in `missing_fields`; set `percent_difference = None` when denominator is `0`; set `season_mismatch = True` when seasons differ.
- `.to_dict()`: Available on `PlayerProfile`, `PlayerStatistics`, `SeasonStatistics`, `StatisticDifference`, and `PlayerComparison` for JSON-compatible serialization without leaking session/transport state.

### Ecosystem Domain Services (`client.<domain>`)
- `client.gameplay`: `get_difficulty(...) -> BoardDifficulty | None`, `get_mines_limit(...) -> MinesLimit | None`, `request_watchers(game_id, *, node=None, timeout=None) -> None` (`GetWatchersWS`, fire-and-forget -> `GameWatchersEvent`), `get_guesses(game_id)` (`GetGuessesWS`, `role="hint"`), `get_win_chance(game_id)` (`GetWinChanceWS`, `role="hint"`), `analyse_board(game_id)` (`AnalyseBoardWS`, `role="hint"`)
- `client.multiplayer`: `get_pvp_data() -> PvpStatus | None`, `get_active_duel() -> ActiveDuel | None`, `get_duel_info(duel_id)`, `get_lobby_data(code)`, `get_pvp_game_data(game_id)`, `sync_lobby_state(code)` (`SyncLobbyStateWS`)
- `client.leaderboards`: `get_ranks_table()`, `get_hof_table()`, `get_players_online_count() -> int | None`, `get_players_online_map() -> OnlinePlayersMap | None`, `get_servers_stats(...) -> ServerStats | None`, `check_maintenance() -> MaintenanceStatus | None`, `fetch_players_online(...) -> TablePage | None`, `fetch_best_players(...) -> TablePage | None`, `fetch_best_results(...) -> TablePage | None`, `get_scores_table(...)`, `get_stat_aggregate(...)`, `get_rewards_table(...)`, `check_season_reward()`, `fetch_user_worth_table(...) -> TablePage | None`, `fetch_user_result_my_table(...) -> TablePage | None`, `fetch_user_result_news_table(...) -> TablePage | None`, `fetch_level_stat_table(...) -> TablePage | None`, `fetch_chat_message_table(...) -> TablePage | None`, `get_game_series(game_id, category)`
- `client.quests`: `get_quests()`, `fetch_quest_table(...) -> TablePage | None`, `get_global_quest_positions(global_quest_id, *, is_limit=False)`, `get_send_friend_quest_data(friend_id)` (`friend_id=-1` or positive int)
- `client.arena`: `check_active_arena() -> ActiveArenaStatus | None`, `fetch_arena_table(...) -> TablePage | None`, `get_arena_data()`, `get_arena_detail(arena_id)`, `fetch_arena_best_results(...) -> TablePage | None`
- `client.equipment`: `get_equipment_data() -> EquipmentSnapshot | None`, `get_talents_data() -> TalentsSnapshot | None`, `get_all_talents(params=None)` (`GetAllTalentsWS`, build `1089`), `get_talent_points_table() -> TalentPointsTableSnapshot | None` (dict-like, raw-preserving; `expToTp` runtime-response-verified top-level field), `get_mercy_system() -> MercySystemSnapshot | None` (dict-like, raw-preserving; `mercySystem` runtime-response-verified top-level field), `get_equipment_quality() -> EquipmentQualityInfo | None`, `get_user_items(...) -> UserItemsInventory | None`, `get_custom_talents_data(...) -> CustomTalentsSnapshot | None`, `get_custom_talent_detail(talent_id) -> CustomTalentDetail | None`, `get_skill_points_table(skill_type="mastery") -> SkillPointsTable | None` (raw-preserving), `get_burn_data(item_type)`, `get_initiation_data()`.
  - M12/M19 profile coverage: equipment/talent/custom-talent/inventory models preserve `raw_payload`/`extra` for unverified/unknown fields. Item/equipment IDs/counts may be exposed when observed, but **item/equipment display names are not fabricated** when no verified source exists.
- `client.marketplace`: `get_market_price(...) -> MarketPrice | None`, `get_estimated_price(...) -> EstimatedPrice | None`, `get_items_price(...)`, `get_economy_data() -> EconomyOverview | None`, `fetch_trades(...) -> TablePage | None`, `fetch_exchanges(...) -> TablePage | None`, `get_trade_detail(trade_id, *, visit=False)`, `get_exchange_detail(exchange_id)`, `check_exchanges_exist()`, `check_success_exchanges()`, `check_success_trades()`, `get_best_offer_trade(item_type, item_price)`, `get_new_trade_data(category=0)`, `get_new_exchange_data(buyer_id)`, `get_rates_graph_data(*, date_from, item, currency)`, `get_worth_graph_data(*, date_from, currency, user_id=None)`, `fetch_nft_table(...) -> TablePage | None`
- `client.events_api`: `get_event_shop_data()`, `get_all_events() -> list[dict]`, `get_convert_log()`, `get_wheel_data(*, init_render=True)`
- `client.championship`: `get_all_championships() -> list[dict]`, `get_champ_arena_data() -> ChampArenaStatus | None`, `check_champ_reward()`, `fetch_champ_best_results(...) -> TablePage | None`, `get_champ_lobbies(champ_id)`, `get_haunted_boards(champ_id)`, `check_champ_reward_issued() -> bool | None`
- `client.shop`: `get_shop_data()`, `check_special_offers()`, `get_billing_init_data()` (`InitBillingWS`, `SessionScoped`)
- `client.help`: `get_help_page(page, lang="en") -> HelpPage | None`, `get_guides()`
- `client.chat`: `get_contacts()`, `load_more_messages(channel_id, from_message_id) -> None` (`LoadMoreWS`, fire-and-forget -> `ChatLoadMoreEvent`), `init_chat(general_channels=None, *, need_notes_channel=False) -> None` (`InitChatWS`, fire-and-forget -> `InitChatEvent`)
- `client.account`: `get_entitlements() -> AccountEntitlements`, `get_user_info(...) -> UserProfileSummary | None` (dict-like backward compatible), `get_sessions() -> list[UserSessionRecord]`, `get_wallet_data() -> WalletSummary | None`, `get_emc_data()`, `get_nft(user_id=None, *, is_update=False)`, `get_recap(year, *, user_id=None)`
- `client.player`: `search()`, `get_profile()`, `get_profiles()`, `compare()`

### Profile data integration (M20, pure-data)

- `integrate_profile_data(...) -> IntegratedProfile`: pure/local function that combines already-fetched profile snapshots (`PlayerProfile`, `UserProfileSummary`, `UserItemsInventory`, `EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`, `MercySystemSnapshot`, `TalentPointsTableSnapshot`, `SkillPointsTable`, `EquipmentQualityInfo`, worth/result `TablePage`s). No network/RPC/auth side effects.
- Preserves provenance (`ProfileSourceRef`), per-field candidates (`IntegratedField`), raw IDs/snapshots, and explicit states: `present` / `missing` / `null` / `unknown` / `unresolved` / `conflict`.
- Never fabricates missing values, never promotes static metadata to runtime-verified facts, and never picks a canonical source on conflicts (conflicts are reported with candidates).
- Metadata resolution is additive/optional (`resolve_metadata`, explicit `build`/`locale`); unresolved/ambiguous/unsupported mappings remain explicit.

- `client.servers`: `list_game_servers(*, continent=None)`, `get_game_server(node_id)`, `list_candidates(role=None)` (compat), `probe(role="game", *, limit=None, stagger_seconds=None)`, `select_best(role="game", ...)`, `set_preference(server, *, persist=None, apply=False, ...)`, `failover(role="main")` (compat, disabled).

### Typed Events (`client.events`)
- `subscribe(event_name, handler)` / `subscribe_unknown(handler)`: Raw event callbacks returning `unsubscribe()`.
- `subscribe_typed(event_name, handler)` / `subscribe_domain(domain, handler)` / `subscribe_all(handler)`: Typed `PushEvent` subclasses covering all `47` catalog typed events, `9` protocol events, and `4` synthetic SDK events (`client_version_changed`, `server_selection_changed`, `server_selection_apply_failed`, `server_selection_failover`) with secret redaction and automatic empty-list cleanup on `unsubscribe()`. `RoleConnection` dispatches `connect`, `connect_error`, and `disconnect` lifecycle events cleanly.
- `async stream(*, event_name=None, domain=None, max_queue=256, overflow_policy="drop_oldest") -> AsyncIterator[PushEvent]`: Bounded async event stream with configurable overflow policy (`"drop_oldest"`, `"drop_newest"`, `"raise"` -> `StreamOverflowError`) and automatic cleanup on `aclosing()`/exit/cancellation.
- `validate_event(event_name, payload) -> bool`: Catalog and payload shape validation.

### Official CLI (`msw-sdk`)

Primary executable:

```bash
msw-sdk --help
msw-sdk --version
```

Command tree:

- `msw-sdk auth login [--username USER] [--password-stdin] [--otp-code CODE] [--save-session] [--session-file PATH] [--overwrite-session] [--json]`
- `msw-sdk auth status [--session-file PATH] [--live] [--connect-role ROLE] [--json]`
- `msw-sdk auth logout [--session-file PATH] [--delete-session-file] [--json]`
- `msw-sdk session save <source> [--session-file PATH] [--overwrite-session] [--json]`
- `msw-sdk session restore [--session-file PATH] [--connect ROLE] [--json]`
- `msw-sdk session inspect [PATH] [--session-file PATH] [--live] [--connect ROLE] [--json]`
- `msw-sdk profile [show] [--user-id ID] [--session-file PATH] [--json]`
- `msw-sdk profile inventory [--user-id ID] [--session-file PATH] [--json]`
- `msw-sdk profile equipment [--session-file PATH] [--json]`
- `msw-sdk profile talents [--session-file PATH] [--json]`

JSON success envelope:

```json
{"ok": true, "command": "session.inspect", "data": {"...": "..."}}
```

JSON error envelope:

```json
{"ok": false, "command": "auth.status", "error": {"code": "session_expired", "message": "...", "exit_code": 3}}
```

Exit codes: `0` success, `1` generic, `2` usage/input, `3` auth/session, `4` network/transport, `5` not found, `130` interrupted.

Safety: local session inspection is offline; login/restore/save/logout are explicit; no credentials/tokens are emitted in JSON or human output.

Legacy inspector remains:

- `python3 -m minesweeper_sdk inspect ...`

## `WritePolicyConfig` (`ClientConfig.write_policy`, Safety Policy v2)
- Exported from `minesweeper_sdk`: `WriteRiskTier`, `WritePolicyConfig`, `WritePolicyDecision`, `classify_write_risk()`, `evaluate_write_policy()`.
- Safe by default: `write_policy=None` preserves legacy `allow_state_changing`/`allow_unsafe_controllers` gating; when `WritePolicyConfig` is supplied, all write flags default to `False` and `PERMANENTLY_FORBIDDEN` controllers (`48 Administrative` + `DeleteAccountWS`) are always denied even if `allow_unsafe_controllers=True` or allowlisted.
- `HIGH_RISK_FINANCIAL` requires **both** `allow_financial_writes=True` and explicit membership in `allowed_controllers`.
- Supports `dry_run=True` (validates and invokes sanitized `audit_hook` with param keys only, without sending any packet) and `strict_validation=True`.
- See [WRITE_API_ASSESSMENT.md](WRITE_API_ASSESSMENT.md) for the complete `155`-controller assessment and trading preconditions.

## `ServerSelectionConfig` (`ClientConfig.server_selection`)
- `mode: "auto" | "best" | "manual" | "preferred" = "auto"` (`auto` aliases frontend `_best`)
- `preferred_server: str | None = None` (selectable game node id)
- `probe_timeout: float = 6.0` (frontend `ps.h39` timeout)
- `probe_kind: "http_ping" | "ws_handshake" = "http_ping"` (`http_ping` matches frontend; `ws_handshake` is diagnostic)
- `best_stagger_seconds: float = 5.0` (frontend `_best` stagger)
- `dialog_stagger_seconds: float = 0.1` (dialog ping stagger)
- `max_probe_concurrency: int = 8`
- `environment: "production" | "development" = "production"`
- `base_domain: str = "minesweeper.online"`
- `persist_preference: bool = False`
- `preference_file: str | Path | None = None`

Safety/semantics: catalog from `fe.a93` topology; only `role=="game" && continent!=null` are user-selectable; extra instances (`continent:null`) are resolved via `userId%allowedInstances` with `maintenanceFor` exclusion; no fake server-change RPC; server change is preference + controlled reinit; session portability across servers is UNKNOWN and not assumed; no automatic failover of identity-bound roles.

## Exception Hierarchy (`minesweeper_sdk.exceptions`)
- `MinesweeperSDKError` (base)
  - `ConfigError`
  - `TransportError` -> `ConnectionClosedError`
  - `ProtocolError`
  - `AuthorizationError` -> `SessionExpiredError`, `TwoFactorRequiredError`
  - `ValidationError`
  - `UnknownControllerError`
  - `UnsafeControllerError`
  - `RPCTimeoutError`
  - `AuthorizedWaitTimeoutError`
  - `ServerRPCError` -> `RPCResponseError` (correlated non-`ApiEvent`/`SkipEvent` protocol error or unhandled response handler)

## Profile Metadata Catalog (M13/M36, static/provenance-backed & live-sync)

- `load_profile_metadata_catalog(name="profile_metadata_catalog.en-1064.json") -> MetadataCatalog`: loads a bundled metadata catalog extracted from local static assets (`assets/en-1064.js`, cross-referenced with `assets/index-1064.js`).
- `load_latest_profile_metadata_catalog(locale: str = "en") -> MetadataCatalog`: loads the latest bundled profile metadata catalog for the locale (currently `en-1089`).
- `SUPPORTED_LOCALES`: tuple/set of supported metadata locales for catalog loading and live sync.
- `parse_locale_messages_js(js_text: str) -> dict[str, str]`: parses localization message mappings from a frontend `/js/{locale}-{build}.js` asset bundle.
- `build_metadata_catalog_from_messages(messages, *, build, locale="en", ...) -> MetadataCatalog`: builds a provenance-backed `MetadataCatalog` from parsed locale message entries.
- `default_metadata_cache_dir() -> Path`: resolves the default metadata cache directory (`~/.cache/minesweeper-sdk/metadata/`), overridable via the `MSW_METADATA_CACHE_DIR` environment variable.
- `load_cached_metadata_catalog(locale="en", build=None, *, cache_dir=None) -> MetadataCatalog | None` / `save_cached_metadata_catalog(catalog, *, cache_dir=None) -> Path`: read and persist cached catalog JSON files in the metadata cache directory.
- `sync_metadata_catalog(*, locale="en", build=None, force=False, cache_dir=None, ...) -> MetadataCatalog`: checks the local cache (`~/.cache/minesweeper-sdk/metadata/` or `MSW_METADATA_CACHE_DIR`), fetches `/js/{locale}-{build}.js` when needed (or when `force=True`), parses and caches the updated catalog, and falls back safely to cached or bundled catalogs on failure.
- Provenance: bundled catalogs include `en-1064` (build `1064`, locale `en`) and `en-1089` (build `1089`, locale `en`). Each record carries `evidence_level` (`observed` for bundled static catalogs), confidence, localization key, and source metadata.
- Lookup API (returns `MetadataRecord | None`, never fabricates): `lookup()`, `lookup_gem()`, `lookup_equipment_part()`, `lookup_arena_coin()`, `lookup_equipment_type()`, `lookup_equipment_rarity()`, `lookup_equipment_item_name(rarity_id,type_id)`, `lookup_talent_name()`.
- Covered (observed/static): gem names (`gem_*`), equipment type/rank/rarity labels (`equipment_item_*`, `equipment_rarity_*`), equipment part names (`equipment_parts_*`), arena coin names, talent display names (`talent_<id>`), EMC token labels; M18 adds observed numeric-ID records for token (51-58, generic), essence (300-304), and fixed resources (15/16/104/110).
- Not covered / not verified: runtime-verified API fixture mapping for encoded inventory `itemType` IDs, equipment instance name resolution from real `GetUserItemsWS`/`GetEquipmentDataWS` payloads, custom talent semantic fields, quality/slot internal semantics, non-`en` locales unless synced/supported, future builds without live sync. Unknown IDs return `None`; preserve raw IDs/payloads.

## Inventory/Equipment Metadata Resolver (M18, static-observed)

- `classify_inventory_item_category(item_id) -> dict`: conservative build-1064 static category hint (`gem`, `equipment_part`, `arena_coin`, `token`, `essence`, `resource`, `custom_talent_instance`, `encoded_equipment_item_type_candidate`, `unknown`). No name guessing.
- `resolve_inventory_metadata(item_id, *, category=None, catalog=None, build=None, locale=None) -> InventoryMetadataResolution`: unified safe resolver. Returns explicit `resolution_status` (`resolved|unresolved|unknown_category|unsupported_build|locale_unavailable|ambiguous_mapping`), `display_name` only when resolved, plus build/locale/source/provenance/evidence/confidence/notes.
- `resolve_inventory_metadata_many(item_ids, ...) -> list[InventoryMetadataResolution]`: batch resolution; preserves input order and per-item status (no all-or-nothing failure).
- `resolve_decoded_equipment_metadata(decoded_or_item_type, *, catalog=None, build=None, locale=None) -> InventoryMetadataResolution`: resolves from raw equipment itemType or decoded object via `equipment_codec` + catalog; never fabricates.
- `MetadataCatalog.resolve_id/resolve_many/query/list_entity_types/records_for(...)`: build/locale-guarded catalog access; conflicting duplicate mappings return `ambiguous_mapping`.

Limits: static-observed build-1064/en evidence only. Not runtime-verified. Generic labels (e.g. token 51-58 => "Minetoken") remain explicitly labeled; custom talent instances and unknown IDs remain unresolved.

## Inventory/Equipment Schema Discovery (M14, observed/static-code-derived)

- `decode_equipment_item_type(item_type) -> EquipmentItemTypeDecoded`: decodes encoded equipment itemType using build-1064 observed static formula (`assets/index-1064.js` `i152/g286/P20`). Returns structural fields (`type_id`, `gem_id`, `upgrade`, `quality`, `rarity_id`, `perfect_level`, `props`, `gems`, `encoding_variant`) with evidence metadata. **Not runtime-verified against live API fixtures.**
- `resolve_equipment_item_type(item_type, *, catalog=None) -> EquipmentItemResolution`: attaches M13 catalog labels (type/rarity/gem/rarity+type label) when the ID is classifiable as encoded equipment. No fabricated names; unresolved labels are `None`.
- `is_probably_encoded_equipment_item_type(item_type) -> bool`: heuristic guard using observed build-1064 ID ranges/lists (avoids misclassifying gem/part/coin/token IDs as equipment).
- `classify_inventory_item_id(item_id) -> dict`: lightweight observed category classification (`gem`, `equipment_part`, `arena_coin`, `token`, `custom_talent_instance`, `encoded_equipment_item_type_candidate`, `unknown`).
- Safety/limits: no network, no side effects. Preserve raw payload/IDs. Do not treat decoded result as verified runtime schema. Only build-1064 static evidence; real API fixtures still needed to confirm that inventory `itemType` values use this same encoding in all contexts.

## Runtime Profile Evidence Pipeline (M16, local/offline only)

Local-only pipeline for **user-supplied redacted** runtime profile fixtures. No login/2FA, no session/credential file reads, no authenticated RPC, no transactions/account changes, no network capture/requests, and no automatic runtime verification.

- `minesweeper_sdk.evidence_pipeline` exports:
  - `import_fixture_json(raw_json, *, source_name="<inline>", max_bytes=256*1024, sensitive_keys=None, redact_value_patterns=False) -> tuple[ImportedFixture, EvidenceReport]`
  - `load_fixture_file(path, ...)` / `import_fixture_file(path, ...)` (alias): read fixture file without mutating source.
  - `save_redacted_fixture(imported, path, *, overwrite=False) -> Path`: writes only redacted fixture payload/metadata.
  - `redact_sensitive_data(payload, *, sensitive_keys=None, redact_value_patterns=False) -> tuple[Any, RedactionSummary]`: key-based best-effort redaction (deep copy; fail-closed on unsafe copy).
  - `compare_fixture_to_decoders(imported)` / `discover_decoders()` for observational comparison against existing M14/M15 decoders.
  - Types: `ImportedFixture`, `EvidenceReport`, `ValidationResult`, `ValidationIssue`, `RedactionSummary`, `FixtureClassification`, `VerificationStatus`, `FixtureImportError`/`FixtureValidationError`/`FixtureRedactionError`.

Behavior/limits:
- Supported endpoint scope (M16+M17): `GetUserDetailDataWS`, `GetEquipmentDataWS`, `GetUserItemsWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS`, `GetTalentsDataWS`, `GetMercySystemWS`, `GetTalentPointsTableWS`, `GetSkillPointsTableWS`.
- Required metadata: `endpoint`, `build`, `classification`, and an object payload (`payload`/`data`/`response`/`body`/`response_payload`).
- Classification values: `template`, `synthetic`, `static_observed`, `runtime_candidate`, `runtime_verified`.
- Pipeline never auto-promotes to `runtime_verified`; runtime-claimed fixtures are capped to `runtime_candidate` when structurally/provenance-complete, else `incomplete`.
- Redaction is case-insensitive and nested-aware for common sensitive keys (session/token/cookie/authorization/password/secret/otp/email/phone/ip/device etc.); it reports redacted paths/rules but never original values. Best-effort only: manual review still required.
- Decoder comparisons are observational only (uses M14/M15 `equipment_codec` decoders when present). Unknown/mismatch/unsupported does not mutate source data and does not prove runtime correctness.
- Size guard: oversized fixtures rejected (`MAX_FIXTURE_BYTES`, default 256 KiB). Malformed JSON/missing required metadata/unsupported endpoint produce structured errors/issues.
- Template/synthetic fixtures are not runtime evidence. Real runtime verification still requires user-supplied redacted runtime fixtures and independent review.

## Runtime Schema Verification (M17, local/offline only)

M17 adds evidence-bound schema verification on top of M16 fixtures and existing local protocol evidence. No login/2FA, no session/credential reads, no authenticated RPC, no network capture, no auto-collection.

- `minesweeper_sdk.evidence_pipeline` M17 exports:
  - `observe_payload_schema(payload, *, endpoint, build=None, fixture_id=None, evidence_ref=None, classification="unknown", verification_status="unknown", max_depth=8) -> SchemaContract`
  - `build_schema_contract_from_fixture(imported, *, evidence_ref=None) -> SchemaContract`
  - `build_contract_from_protocol_controller(controller_name, *, protocol_root="protocol/controllers", evidence_ref=None) -> SchemaContract | None`
  - `build_profile_schema_inventory(*, protocol_root="protocol/controllers") -> dict[str, dict[str, Any]]`
  - `compare_schema_contracts(old, new, *, allow_cross_endpoint=False) -> SchemaDriftReport`
  - `save_schema_contract(...)` / `load_schema_contract(...)` / `summarize_schema_contract(...)`
  - Types: `SchemaContract`, `SchemaFieldContract`, `SchemaDriftReport`, `SchemaDriftItem`

Schema contract fields (per observed path): `field_path`, `observed_types`, `required/optional/nullable` (unknown when not provable), `presence` (`present|null|missing|unknown`), source endpoint, evidence ref, build, verification status, classification, notes. Dynamic-key maps are represented with `*` wildcard paths.

Drift report compares two contracts and reports `added`, `removed`, `type_changed`, `nullability_changed`, `structure_changed`, `presence_changed` with confidence/notes. It does **not** auto-fix SDK models. Incomplete/non-runtime-verified evidence downgrades confidence and adds ambiguity notes to avoid false-positive drift claims.

Limits: contracts reflect only inspected evidence (not complete server schema). Missing may mean absent/optional/redacted/unseen. Template/synthetic fixtures are never runtime evidence. Real runtime schema verification still requires user-supplied redacted runtime fixtures.
