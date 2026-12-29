# Changelog

## 0.11.0 (2026-12-29)

### Repository Reorganization (`src/` Layout) & Evidence Tiers
- Migrated Python SDK package to standard `src/` layout (`src/minesweeper_sdk/`) while preserving `minesweeper_sdk` import name, PEP 561 `py.typed` marker, and bundled `_protocol_data/` for standalone wheel/sdist installs.
- Consolidated normalized protocol definitions (`http-api/`, `websocket/`, `routers/`, `schemas/`, and `runtime/` metadata JSONs) under `protocol/`.
- Consolidated discovery snippets, `inventory.json`, `FEATURE_MAP.*`, and `COVERAGE_MATRIX.md` under `discovery/`.
- Classified protocol evidence under `evidence/STATIC_VERIFIED/`, `evidence/MOCK_VERIFIED/`, and `evidence/LIVE_VERIFIED/`.
- Separated user-facing documentation (`docs/`) from internal reconnaissance, protocol, and audit reports (`docs/reports/`), and added `docs/README.md`.
- Organized runnable examples by domain under `examples/` (`auth/`, `player/`, `events/`, `domains/`, plus `examples/offline_capabilities.py`).
- Organized tests into `tests/unit/`, `tests/integration/`, `tests/protocol/`, and `tests/fixtures/`.
- Updated `pyproject.toml`, `.gitignore`, `scripts/*.py`, internal markdown links, and added `tests/protocol/test_repo_layout_and_protocol.py`.

### Evidence-First Server Selection Redesign & Auth/2FA Hardening
- Replaced v1 server selection/failover with frontend-aligned redesign:
  - `GameServerCatalog`: loads `fe.a93` topology (prod/dev), exposes selectable game nodes only (`role=="game" && continent!=null`), keeps extra instances (`continent:null`) as instance metadata.
  - `RoleEndpointResolver`: verified mapping for `main/hint/chat/watcher/game`; unknown roles return explicit `UNKNOWN` (no guessing).
  - `ServerSelectionPolicy`: `_best` geo ranking with `distanceFactor/cnDistanceFactor`, staggered `/ping` probes (6s, body `OK`), manual/preferred, instance resolution `[parent,...extra].filter(!maintenanceFor)[userId%len]`.
  - Server preference persistence (`ServerPreferenceStore`) is opt-in and separate from session secrets.
  - Controlled reinitialization via `client.set_game_server(..., apply=...)` / `client.reinitialize_server_context()`; no fake server-change RPC, no credential/session deletion.
- `ClientConfig.server_selection` redesigned: `mode` supports `auto|best|manual|preferred`, default probe is `http_ping` timeout 6s, adds stagger/env/domain/persistence fields; removes v1 auto-failover tuning fields.
- `client.failover_role()` is now a compatibility shim returning `switched=False` with explicit reason (automatic failover disabled; identity-bound/session portability `UNKNOWN`).
- `client.servers` updated: `list_game_servers()`, `set_preference()`, game-focused probe/select; legacy `list_candidates()` retained as compatibility.
- Added `connect()` and `from_session_file()` optional game server selection parameters (`game_server`, `apply_server`, `persist_server`, geo/maintenance hints, `connect_role` on restore) for safe auth/bootstrap integration.
- `set_game_server()` resolves explicit/manual node selections directly (not routed through best-mode geolocation) while preserving controlled reinit and no session-portability assumptions.
- Added configurable per-call `timeout` for `client.auth.login()`, `client.auth.complete_2fa()`, and `client.auth.resend_2fa()` (backward compatible; defaults to `ClientConfig.request_timeout`).
- Added ambiguous 2FA verification & post-2FA recovery: `RPCTimeoutError`/`ConnectionClosedError`/`TransportError` during `complete_2fa()` do not auto-resubmit OTP and preserve the pending challenge in the same client/process for manual recovery.
- Added `client.auth.get_pending_2fa_challenge()` and `TwoFactorChallenge.to_safe_dict()` for redacted, non-secret challenge inspection.
- Evidence limits (`UNKNOWN`): session/ticket portability across servers; backend `maintenanceFor/useCache/port` contracts; `/servers` route behavior; all-`_best`-probes-failed frontend branch.

### Official `msw-sdk` CLI & Option 1 Consolidation
- Added official thin `msw-sdk` CLI (`minesweeper_sdk.cli:main`) supporting explicit `auth` (`login`, `status`, `logout`), `session` (`save`, `restore`, `inspect`), and read-only `profile` (`show`, `inventory`, `equipment`, `talents`) commands with strict secret redaction, stable `--json` envelopes, and no automatic auth side effects.
- Added player-oriented terminal profile presentation with source-backed equipment rarity text + ANSI colors (`NO_COLOR`/TTY-aware) and verified build-1064 field parity (rank, season, league, endurance, upgrades, quality, gems, boosts).
- Approved and implemented **Option 1** CLI consolidation: folded offline protocol inspection (`msw-sdk info [--root PATH] [--json]` and `msw-sdk inspect [...] [--json]`) into `msw-sdk` and added deprecation warning on legacy `minesweeper-sdk` (`minesweeper_sdk.__main__:main`), retaining legacy compatibility before future removal.

### M31–M34 Protocol, Read-Only Expansion, Events & Safety Policy v2
- **M31 — Full API Inventory & Registry Sync**: Fixed `_find_sdk_controllers()` drift in `scripts/build_evidence_registry.py`, added `scripts/audit_api_inventory.py`, reconciled `discovery/COVERAGE_MATRIX.md` and `discovery/API_INVENTORY_AUDIT.json`, and established the 4-phase audit baseline.
- **M32 — Read-Only Expansion, Edge-Case Fixes & Live Evidence**:
  - Fixed JSON `null` coercion for `itemType`/`coinClass` in `MarketplaceService` and excluded `bool` from numeric `isinstance` checks in `auth/session.py`, `auth/post_2fa.py`, `server_selection.py`, `domains/account.py`, and `domains/leaderboards.py`.
  - Added 23 safe read-only domain wrappers (9 market/account Wave 2A/2B + 14 domain Wave 2B/2C) while keeping `side_effect_caution` endpoints unwrapped.
  - Expanded `evidence_pipeline` `SUPPORTED_ENDPOINTS` to all 92 safe read-only controllers and added `build_readonly_schema_inventory()`.
  - Added opt-in `scripts/verify_readonly_live.py` with hard-coded blocked controllers, strict redaction, and safe parameter defaults (`isUpdate=False`, `tradeDetailVisit=False`).
- **M33 — Events Completion, Schema Enrichment & Build 1089 Sync**:
  - Resolved event-pipeline defects (`EV-1..EV-3`): fixed `EVENT_DOMAIN_MAP` (`LoadMoreEvent` -> `ChatLoadMoreEvent`, added `server_selection_*`), registered `SYNTHETIC_SDK_EVENTS` separately, and dispatched `connect`/`connect_error`/`disconnect` lifecycle events in `RoleConnection`.
  - Added frozen typed `PushEvent` subclasses for all `47` typed + `9` protocol + `4` synthetic events.
  - Enriched all `47` typed events in `protocol/EVENT_CATALOG.json` with `payload_schema` and all `15` `Fetch*TableWS` controllers with `table_query_wrapper_fields`/`table_params_fields`, mirrored under `src/minesweeper_sdk/_protocol_data/protocol/`, and hardened `SchemaValidator.validate_request()`.
  - Synced catalog to live Build `1089` (`250 -> 254` controllers; `CLIENT_BUILD_VERSION = 1089`), adding `equipment.get_all_talents()`, `gameplay.get_guesses()`, and `gameplay.get_win_chance()`.
  - Re-probed read-only live endpoints (`66/78` runtime-response-verified in Build `1089` run; cumulative `74` `LIVE_VERIFIED` after M34).
- **M34 — Safety Policy v2, Unknown Reclassification & Write API Assessment**:
  - Added Safety Policy v2 (`src/minesweeper_sdk/write_policy.py`): `WriteRiskTier`, `WritePolicyConfig`, `WritePolicyDecision`, fail-closed `classify_write_risk()`, `dry_run`, `strict_validation`, sanitized `audit_hook`, and hard-denial of `49` `permanently_forbidden` controllers (`48` `Administrative` + `DeleteAccountWS`).
  - Reclassified all `16` former `Unknown` controllers (`0` `Unknown` remaining): `12 -> StateChanging`, `2 -> PublicReadOnly` (`AnalyseBoardWS`, `SyncLobbyStateWS`), `2 -> SessionScoped` (`InitBillingWS`, `InitChatWS`), and added 4 read/bootstrap wrappers (`sync_lobby_state`, `analyse_board`, `get_billing_init_data`, `init_chat`).
  - Generated [`docs/WRITE_API_ASSESSMENT.md`](docs/WRITE_API_ASSESSMENT.md) and [`discovery/WRITE_API_ASSESSMENT.json`](discovery/WRITE_API_ASSESSMENT.json) covering all `155` non-read controllers, `5` `side_effect_caution` reads, and `2` caution-flag read parameters; live opt-in probe verified `InitBillingWS`, bringing total to **`74` `LIVE_VERIFIED`** (`70` with saved redacted captures) and **`99` safe public/session controllers**.

### M35–M36 — Quickstart Reconciliation, CI Cleanup, Build `1089` Metadata Catalog & Release `0.11.0`
- Reconciled `examples/auth/authenticated_quickstart.py`: moved `import json` to top-level stdlib imports, guarded `profile` against `None`, and resolved 3 Ruff `UP041` (`asyncio.TimeoutError` alias) lint errors.
- Removed temporary `--exclude`/`--skip` flags for `examples/auth/authenticated_quickstart.py` from `.github/workflows/ci.yml` and added `msw-sdk info --json` / `msw-sdk inspect --json` wheel smoke checks alongside backward-compatibility checks for deprecated `minesweeper-sdk`.
- Added bundled Build `1089` English profile metadata catalog (`src/minesweeper_sdk/data/profile_metadata_catalog.en-1089.json`, `511` records across 18 entity types) via reproducible `scripts/build_profile_metadata_catalog.py`, preserving `load_profile_metadata_catalog()` default `en-1064` for backward compatibility and exposing `load_latest_profile_metadata_catalog()`.
- Added zero-maintenance dynamic metadata sync (`src/minesweeper_sdk/metadata_sync.py`): strict JSON-only `parse_locale_messages_js()` (no `eval`), `build_metadata_catalog_from_messages()`, `HttpBootstrapClient.fetch_locale_messages_js()`, 3-tier `sync_metadata_catalog()` (bundled -> `~/.cache/minesweeper-sdk/metadata/` -> HTTP fetch -> fallback), `client.metadata_catalog`, `client.refresh_metadata_catalog()`, and dynamic category lookup in `resolve_inventory_metadata()`.
- Integrated live catalog sync & new inventory display groups (`Event Items`, `Arena Tickets`, `Talents`) into `msw-sdk profile` (reducing live profile unresolved items from `27` down to `1` unmapped ID `59`).
- Bumped package version to `0.11.0` and synchronized `README.md`, `docs/CLI.md`, `docs/QUICKSTART.md`, `docs/API_REFERENCE.md`, and `docs/HANDOFF.md`.

## 0.10.0 (2026-11-27)
- Expanded read-only domain coverage with 9 `SCHEMA_KNOWN` endpoints backed by `assets/index-1064.js` and `protocol/controllers/*.json` (without guessing unverified fields):
  - `ArenaService.get_arena_detail(arena_id)` (`GetArenaDetailDataWS`)
  - `MarketplaceService.get_trade_detail(trade_id, *, visit=False)` (`GetTradeDetailDataWS`) and `get_exchange_detail(exchange_id)` (`GetExchangeDetailDataWS`)
  - `ChampionshipService.check_champ_reward()` (`CheckChampRewardWS`)
  - `EventsService.get_convert_log()` (`GetConvertLogWS`)
  - `EquipmentService.get_custom_talent_detail(talent_id)` (`GetCustomTalentDetailDataWS`)
  - `MultiplayerService.get_duel_info(duel_id)` (`GetDuelInfoWS`), `get_lobby_data(code)` (`GetLobbyDataWS`), and `get_pvp_game_data(game_id)` (`GetPvpGameDataWS`)
- Re-audited all 250 controllers in `discovery/COVERAGE_MATRIX.md` with explicit classifications (`LIVE_VERIFIED`, `IMPLEMENTED`, `SCHEMA_KNOWN`, `BLOCKED`, `UNSUPPORTED`).
- Added validation and mock tests in `tests/test_v010_coverage.py` and updated `API_REFERENCE.md`.

## 0.9.0 (2026-11-27)
- Hardened runtime lifecycle:
  - Added per-role `asyncio.Lock` in `RoleManager.connect_role()` to prevent concurrent connection races and leaked sockets.
  - Added `conn.authorized` readiness checks in `MinesweeperClient.call_rpc()` and `get_player_profiles()`.
  - Ensured `MinesweeperClient.close()` fails any remaining pending RPC futures with `ConnectionClosedError` and clears subscribers.
- Hardened `EventDispatcher`:
  - Added `overflow_policy` (`"drop_oldest"`, `"drop_newest"`, `"raise"` raising `StreamOverflowError`) to `stream()`.
  - Added observable counters (`dispatched_count`, `dropped_count`, `overflow_count`) and optional `on_overflow` callback, plus idempotent `unsubscribe()` guards.
- Added lightweight non-secret `client.diagnostics -> ClientDiagnostics` observability snapshot (including cache hits/misses, active roles, pending RPCs, and event counters).
- Added deterministic reliability, overflow, concurrency, and bounded stress tests in `tests/test_v090_reliability.py`.

## 0.8.0 (2026-11-27)
- Added unified `await client.connect(role="main", session_file=...)` one-step bootstrap helper.
- Added domain-scoped event subscriptions (`EventDispatcher.subscribe_domain()`) and bounded async event streaming (`EventDispatcher.stream()`) with automatic unsubscribe/cancellation cleanup.
- Expanded official `minesweeper-sdk` CLI (`minesweeper_sdk/__main__.py`) with `info`, `auth status`, `session inspect`, `players search`, `player profile`, `leaderboards online`, `events monitor`, structured `--json` output, and consistent exit codes while keeping `inspect` backward compatible.
- Added v0.8.0 DX, event-stream, and CLI tests in `tests/test_v080_dx_and_cli.py`, and updated `README.md` and `API_REFERENCE.md`.

## 0.7.0 (2026-11-27)
- Verified and implemented `EquipmentService.get_skill_points_table(skill_type="mastery") -> SkillPointsTable | None` (`GetSkillPointsTableWS`, `LIVE_VERIFIED` for `"mastery"` and `"ws"`), bringing total live-verified controllers to 55.
- Added `EVENT_DOMAIN_MAP`, `PushEvent.domain`, subscriber leak cleanup on `unsubscribe()`, `EventDispatcher.subscriber_count`, and optional consecutive-duplicate suppression (`deduplicate_consecutive=True`).
- Added `mypy>=1.10` and strict `[tool.mypy]` configuration in `pyproject.toml`, resolving all static type-checking errors across all 48 modules in `minesweeper_sdk`.
- Added model/export/event contract tests in `tests/test_v070_models_and_events.py`, passive event monitor example `examples/event_monitor.py`, and updated `discovery/COVERAGE_MATRIX.md`.

## 0.6.0 (2026-11-27)
- Added 14 newly live-verified read-only & authenticated domain APIs with typed models:
  - `AccountService`: `get_user_info()` (`GetUserInfoWS`), `get_sessions() -> list[UserSessionRecord]` (`GetSessionsWS`), `get_wallet_data() -> WalletSummary | None` (`GetWalletDataWS`).
  - `LeaderboardsService`: `get_players_online_map() -> OnlinePlayersMap | None` (`GetPlayersOnlineMapWS`), `get_servers_stats() -> ServerStats | None` (`GetServersStatsWS`), `check_maintenance() -> MaintenanceStatus | None` (`CheckMaintenanceWS`), `get_stat_aggregate()` (`GetStatAggregateWS`), `get_rewards_table()` (`GetRewardsTableWS`), `check_season_reward()` (`CheckSeasonRewardWS`).
  - `MarketplaceService`: `get_economy_data() -> EconomyOverview | None` (`GetEconomyDataWS`).
  - `EquipmentService`: `get_equipment_quality() -> EquipmentQualityInfo | None` (`GetEqQualityWS`), `get_user_items() -> UserItemsInventory | None` (`GetUserItemsWS`), `get_custom_talents_data()` (`GetCustomTalentsDataWS`).
  - `ChampionshipService`: `get_champ_arena_data() -> ChampArenaStatus | None` (`GetChampArenaDataWS`).
- Added typed push event system (`PushEvent`, `AuthorizedEvent`, `SessionRevokedEvent`, `ContactsEvent`, `UnknownPushEvent`, `parse_push_event()`) and `EventDispatcher.subscribe_typed()`, `subscribe_all()`, `validate_event()`.
- Generated full 250-controller coverage matrix ([discovery/COVERAGE_MATRIX.md](discovery/COVERAGE_MATRIX.md)), added `examples/ecosystem_overview.py` and `examples/realtime_events.py`, and added unit tests in `tests/test_v060_full_coverage.py`.

## 0.5.3 (2026-11-27)
- Added official end-to-end session restoration APIs: `await MinesweeperClient.from_session_file(path)` and `await client.auth.restore_session(path)`, reusing `load_session_file()` and `StoredSession`.
- Enforced strict no-guest-fallback behavior on restoration: expired or revoked tokens raise `SessionExpiredError` and clear state.
- Enforced authenticated-only guard in `AuthorizationManager.save_session()` so incomplete/guest sessions cannot overwrite a session file.
- Added `--restore-session PATH` CLI option to `examples/authenticated_quickstart.py` and expanded unit tests in `tests/test_session_metadata_and_quickstart.py`.

## 0.5.2 (2026-11-27)
- Fixed `examples/authenticated_quickstart.py` and `AUTHENTICATION_GUIDE.md` to call `client.leaderboards.get_players_online_count()` instead of nonexistent `client.player.get_players_online_count()`.
- Added non-secret `session_id: int | None` (from server `sessionId`) to `SessionInfo` while keeping `session_token` and `ticket` strictly redacted.
- Added strictly opt-in session credential persistence (`save_session_file()`, `load_session_file()`, `StoredSession`, `client.auth.save_session()`, and `--session-file` / `--save-session` flags in `examples/authenticated_quickstart.py`) with `0o600` file permissions.
- Added regression and metadata/persistence tests in `tests/test_session_metadata_and_quickstart.py`.

## 0.5.1 (2026-11-27)
- Fixed live 2FA WebSocket lifecycle where `complete_2fa()` could fail with `ConnectionClosedError` on `main` role:
  - Updated `examples/authenticated_quickstart.py` to run blocking `input()` / `getpass.getpass()` prompts in `asyncio.to_thread()` so the event loop continues servicing Engine.IO `PING`/`PONG` heartbeats while the user retrieves their OTP.
  - Updated `RoleManager.connect_role()` and `MinesweeperClient._send_main_auth_rpc()` to verify both `transport.connected` and `conn.authorized`, reconnecting cleanly if `main` disconnected or lost authorization, and wrapping `asyncio.TimeoutError` into `RPCTimeoutError`.
  - Updated `AuthorizationManager.complete_2fa()` and `resend_2fa()` to preserve the active `TwoFactorChallenge` across base session re-authorization, never auto-resubmit OTPs after ambiguous disconnect/timeout errors, and emit sanitized debug logs under `minesweeper_sdk.auth`.
  - Replaced unhandled tracebacks in `examples/authenticated_quickstart.py` with clear user-facing diagnostics and `--debug` flag support.
- Added regression tests in `tests/test_auth_2fa.py` for post-`SignInWS` socket drops, reconnect challenge preservation, disconnect/timeout non-retry, and state cleanup.

## 0.5.0 (2026-11-27)
- Added complete two-factor authentication (2FA) flow via `User2faWS`: `TwoFactorChallenge`, `TwoFactorRequiredError`, `client.auth.complete_2fa(code)`, and `client.auth.resend_2fa()`.
- Updated `AuthorizationManager.login()` to raise `TwoFactorRequiredError` (a backward-compatible subclass of `AuthorizationError`) with redacted `TwoFactorChallenge` metadata when `SignInWS` returns an `auth` challenge.
- Updated `examples/authenticated_quickstart.py` with interactive hidden 6-digit OTP prompting via `getpass.getpass()`.
- Added comprehensive 2FA unit tests in `tests/test_auth_2fa.py` and updated `AUTHENTICATION_GUIDE.md` and `API_REFERENCE.md`.

## 0.4.3 (2026-11-27)
- Added interactive, secret-redacting live authentication verification CLI (`examples/auth_live_verification.py`) using `getpass` hidden input and `--guest-only` mode.
- Added concurrency, cancellation, lock-release, and identity-change cache-invalidation tests (`tests/test_auth_reliability.py`).
- Updated `AUTHENTICATION_GUIDE.md` with CLI usage and clear distinction between live-verified guest flows and mock-verified account flows.

## 0.4.2 (2026-11-27)
- Hardened `AuthorizationManager` with `asyncio.Lock` serialization, failure/cancellation state cleanup during `login()`, and automatic profile cache invalidation when `user_id` changes.
- Added `AUTHENTICATION_GUIDE.md`, expanded `examples/auth_lifecycle.py`, and added opt-in live account test `tests/test_auth_live_optin.py` (uses `MSW_TEST_USERNAME` / `MSW_TEST_PASSWORD` env vars).

## 0.4.1 (2026-11-27)
- Added official authentication lifecycle APIs on `client.auth`: `initialize()`, `login()`, `refresh()`, `logout()`, `is_authenticated`, and `get_session_info() -> SessionInfo`.
- Updated `SessionState` to distinguish guest vs. authenticated account sessions (`is_authenticated`, `is_guest`, `username`) and apply `SignInWS` credentials cleanly without logging secrets.
- Added `tests/test_auth_system.py` and `examples/auth_lifecycle.py`.

## 0.4.0 (2026-11-27)
- Verified and implemented paginated Marketplace tables (`FetchTradeTableWS`, `FetchExchangeTableWS`), `GetItemsPriceWS`, `CheckExchangesExistWS`, `CheckSuccessExchangesWS`, and `CheckSuccessTradesWS` on `MarketplaceService`.
- Verified and implemented Best Players (`FetchUserStatTableWS`), Game Rankings (`FetchBestResultTableWS`), and `GetScoresTableWS` on `LeaderboardsService`.
- Verified and implemented `GetArenaDataWS` and `FetchArenaBestResultTableWS` on `ArenaService`.
- Reclassified `FetchExchangeTableWS` as `PublicReadOnly` after resolving its `table_query_object` schema; total runtime-verified controllers is now 40.

## 0.3.0 (2026-11-27)
- Added `MarketplaceService` (`client.marketplace`) with `get_market_price()` (`GetMarketPriceWS`) and `get_estimated_price()` (`GetEstPriceWS`).
- Added `TablePage` model and paginated table queries on `LeaderboardsService.fetch_players_online()` (`FetchPlayersOnlineTableWS`), `QuestsService.fetch_quest_table()` (`FetchQuestTableWS`), and `ArenaService.fetch_arena_table()` (`FetchArenaTableWS`).
- Added `EventsService.get_all_events()` (`GetAllEventsWS`), `EquipmentService.get_talent_points_table()` (`GetTalentPointsTableWS`), `EquipmentService.get_mercy_system()` (`GetMercySystemWS`), and `ShopService.check_special_offers()` (`CheckSpecialOffersWS`).
- Verified 9 additional controllers at runtime (`GetMarketPriceWS`, `GetEstPriceWS`, `FetchPlayersOnlineTableWS`, `FetchQuestTableWS`, `FetchArenaTableWS`, `CheckSpecialOffersWS`, `GetTalentPointsTableWS`, `GetMercySystemWS`, `GetAllEventsWS`), bringing total runtime-verified controllers to 29.

## 0.2.0 (2026-11-27)
- Added full ecosystem Feature Map ([ecosystem/FEATURE_MAP.json](discovery/FEATURE_MAP.json), [ecosystem/FEATURE_MAP.md](discovery/FEATURE_MAP.md)) covering all 19 navigation menu categories and 5 toolbar items.
- Added 13 domain service modules under `minesweeper_sdk/domains/` (`gameplay`, `multiplayer`, `leaderboards`, `quests`, `arena`, `equipment`, `events`, `championship`, `shop`, `help`, `chat`, `account`, `player`) exposed on `MinesweeperClient`.
- Verified 7 additional public read-only controllers at runtime (`GetPlayersOnlineCountWS`, `GetAllChampsWS`, `GetShopDataWS`, `GetEventShopDataWS`, `GetEquipmentDataWS`, `GetDifficultyWS`, `GetMinesLimitWS`), bringing runtime-verified controllers to 20.
- Standardized all repository documentation, docstrings, comments, and examples in English.

## 0.1.3 (2026-11-27)
- Added `PlayerStatistics`, `SeasonStatistics`, `StatisticDifference`, and `PlayerComparison` with `.to_dict()` JSON serialization preserving `None` values without exposing session state.
- Added `parse_player_statistics()`, `parse_season_statistics()`, and `compare_players()` in `minesweeper_sdk.stats`.
- Added `MinesweeperClient.get_player_profiles()` with order preservation, batch deduplication, `asyncio.Semaphore` concurrency limiting, and per-query error isolation.

## 0.1.2 (2026-11-27)
- Added `search_players()` (`SearchUserWS`) returning `list[PlayerSearchResult]`.
- Added `get_player_profile(user_id)` (`GetUserDetailDataWS`) returning `PlayerProfile | None` with optional in-memory TTL cache.

## 0.1.1 (2026-11-26)
- Bundled normalized `protocol/` JSON catalog under `minesweeper_sdk/_protocol_data/` for standalone wheel/sdist installations.
- Added per-node `asyncio.Lock` rate limiting, request ID collision prevention, Engine.IO heartbeat timeout, 6-tier `SafetyClass` gating, and idempotent `close()`.

## 0.1.0 (2026-11-26)
- Initial release of `minesweeper_sdk` for Python 3.14 and `aiohttp` 3.14.x.
