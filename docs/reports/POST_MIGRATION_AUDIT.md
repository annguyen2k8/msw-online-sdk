# Post-Migration Repository Audit & SDK Maturity Assessment

**Audit Baseline**: Commit `6683986` on branch `main` (`minesweeper-sdk` `0.10.0`)  
**Repository**: `~/minesweeper-online`  
**Scope**: Repository integrity, SDK architecture, protocol verification boundaries, domain completeness, QA/packaging, and remediation roadmap (no speculative feature implementation).

---

## 1. Executive Summary

Following the repository reorganization at commit `6683986`, the project has a clean `src/` layout (`src/minesweeper_sdk/`), clear separation between user-facing docs (`docs/`) and internal reports (`docs/reports/`), consolidated protocol definitions (`protocol/`), discovery inventories (`discovery/`), tiered evidence (`evidence/`), domain-grouped examples (`examples/`), and structured tests (`tests/`).

### Overall Maturity Verdict

| Dimension | Status | Summary |
| :--- | :--- | :--- |
| **Repository Integrity** | Strong | Zero broken relative links; `protocol/` and `src/minesweeper_sdk/_protocol_data/protocol/` are 100% byte-identical (`250` controllers + 3 catalog JSONs); no legacy root package shadowing. |
| **Core SDK Architecture** | Solid (Beta-grade) | Clean async lifecycle, per-node rate-limit locks, collision-safe `PendingRequestTracker`, 6-tier `SafetyClass` gating, strict secret redaction, and bounded event streaming. |
| **Protocol Evidence Consistency** | **Needs Reconciliation** | Live evidence artifacts (`10` captured) vs. `protocol/controllers/*.json` (`40` `runtime-response-verified`) vs. `discovery/COVERAGE_MATRIX.md` (`53` `LIVE_VERIFIED`) are out of sync. |
| **Domain Completeness** | Read-Only Mature / Mutations Gated | `65` of `250` controllers wrapped (`63` read-only/session-scoped + `2` auth); `29` `PublicReadOnly`/`SessionScoped` controllers remain unwrapped; gameplay/mutation controllers intentionally gated. |
| **QA, Tooling & CI** | **Needs Hardening** | `62 passed, 1 skipped` (`88%` statement coverage after audit fixes); wheel/sdist verified outside repo; **no CI pipeline** (`.github/` absent); `48` `ruff` findings in `src/`; `mypy 2.4.1` crashes on Termux Python `3.14.10` (env issue). |

### Severity Summary

| Severity | Count | Key Themes |
| :--- | :---: | :--- |
| **CRITICAL** | 0 | No secret leaks, no broken runtime packaging, and no regression in core safety gating. |
| **HIGH** | 4 | Protocol verification count drift (`10` vs `40` vs `53`); destructive recon build scripts (`build_protocol_catalog.py`, `build_and_validate.py`); missing CI/CD workflow; duplicated pagination/validation logic across domains. |
| **MEDIUM** | 6 | `EVENT_DOMAIN_MAP` missing `11` catalog events + `1` non-catalog key (`LoadMoreEvent`); `ruff` lint debt (`48` in `src/`, `96` repo-wide); CLI `__main__.py` (`63%`) & `http.py` (`70%`) test gaps; `count=None` `TypeError` bug (fixed in this audit); hardcoded version strings in 3 places; `29` unwrapped `PublicReadOnly`/`SessionScoped` endpoints. |
| **LOW** | 4 | Historical `0.1.1` reports (`HARDENING_AUDIT.md`, `SECURITY_REVIEW.md`, `TEST_COVERAGE.md`, `COMPATIBILITY_MATRIX.md`) carry superseded counts (`72`/`17` vs `73`/`16`) and legacy link labels; `COVERAGE_MATRIX.md` unescaped `|` in 26 rows (fixed in this audit); stale inline prose path in `ARCHITECTURE.md` (fixed in this audit); `git` remote unconfigured. |
| **INFORMATIONAL** | 3 | `mypy 2.4.1` Termux Python `3.14.10` internal error (environment bug); `pip check` failures from unrelated global Termux packages (`opencv_python`, `numpy`, `lxml`, `Brotli`, `pycryptodomex`); git-ignored `discovery/http_calls_raw.json` preserved locally. |

---

## 2. Repository Integrity Findings

### Verified Intact
- **No duplicate package / import shadowing**: Root `minesweeper_sdk/` was removed; `import minesweeper_sdk` resolves strictly to `src/minesweeper_sdk/__init__.py` (editable) or `site-packages/minesweeper_sdk/__init__.py` (wheel). Verified by `tests/protocol/test_repo_layout_and_protocol.py::test_package_resolves_from_src_layout`.
- **Bundled catalog parity**: All `250` files in `protocol/controllers/*.json` plus `EVENT_CATALOG.json`, `REQUEST_SCHEMAS.json`, and `RESPONSE_SCHEMAS.json` match `src/minesweeper_sdk/_protocol_data/protocol/` byte-for-byte.
- **Validation scripts**: `scripts/validate_repo.py`, `scripts/validate_protocol.py`, and `scripts/validate_runtime.py` all pass after migration.
- **Documentation links**: Zero broken relative Markdown links across the entire repository.

### Findings

1. **[HIGH] Destructive / Out-of-Date Regeneration Scripts**
   - **Evidence**:
     - `scripts/build_protocol_catalog.py:211-214` computes `runtime_verification.status` exclusively from `protocol/runtime/RPC_VERIFICATION.json` (`5` verified) + `evidence/LIVE_VERIFIED/selective_verification_redacted.json` (`5` verified). Running it today resets `30` controllers in `protocol/controllers/*.json` from `runtime-response-verified` back to `static-only`, breaking `tests/unit/test_sdk_codecs_and_schemas.py` (`assert runtime_verified_controllers == 40`).
     - `scripts/build_and_validate.py:334-357` writes `discovery/inventory.json` without the `runtime_verification` and `protocol_catalog` blocks, which would break `tests/protocol/test_repo_layout_and_protocol.py::test_evidence_tiers_and_discovery_inventory_intact`.
   - **File paths**: [`scripts/build_protocol_catalog.py`](../../scripts/build_protocol_catalog.py), [`scripts/build_and_validate.py`](../../scripts/build_and_validate.py)
   - **Remediation**: Update `build_and_validate.py` to preserve or merge `runtime_verification` and `protocol_catalog` sections when regenerating `discovery/inventory.json`; add an explicit supplemental verification manifest (e.g., `evidence/LIVE_VERIFIED/`) consumed by `build_protocol_catalog.py` so regeneration is idempotent.

2. **[LOW] Malformed Table Rows in `discovery/COVERAGE_MATRIX.md` (Fixed in Audit)**
   - **Evidence**: `26` rows contained unescaped `| `SkipEvent|None` |`, splitting those Markdown table rows into `10` columns instead of `9`.
   - **File path**: [`discovery/COVERAGE_MATRIX.md`](../../discovery/COVERAGE_MATRIX.md)
   - **Action Taken**: Escaped `SkipEvent\|None` across all `26` rows and added a 9-column invariant assertion to [`tests/protocol/test_repo_layout_and_protocol.py`](../../tests/protocol/test_repo_layout_and_protocol.py).

3. **[LOW] Historical `0.1.1` Audit Reports & Stale Inline Prose References**
   - **Evidence**:
     - [`docs/reports/ARCHITECTURE.md`](ARCHITECTURE.md) line 12 referenced `` `websocket/topology.json` `` instead of `` `protocol/websocket/topology.json` `` (**fixed in this audit**).
     - [`docs/reports/HARDENING_AUDIT.md`](HARDENING_AUDIT.md) and [`docs/reports/SECURITY_REVIEW.md`](SECURITY_REVIEW.md) document `0.1.1` counts (`PublicReadOnly: 72`, `Unknown: 17`, `is_safe_public: 91`), whereas current `SchemaLoader` yields `PublicReadOnly: 73`, `Unknown: 16`, `is_safe_public: 92` (after `FetchExchangeTableWS` reclassification in `0.4.0`).
     - [`docs/reports/TEST_COVERAGE.md`](TEST_COVERAGE.md) still shows `0.1.1` (`17 passed`, `87%`) and legacy `tests/test_*.py` link labels (while link targets are valid).
     - [`docs/PROTOCOL_COMPATIBILITY.md`](../PROTOCOL_COMPATIBILITY.md) still states `Runtime-response-verified (10)` and `Static-only (238)`, contradicting `40` in `protocol/controllers/*.json` and `53` in `discovery/COVERAGE_MATRIX.md`.
   - **Remediation**: Add a clear "Historical Snapshot (`0.1.1`)" banner to the `0.1.1` reports or supersede them via this audit; reconcile `docs/PROTOCOL_COMPATIBILITY.md` once protocol evidence tiers are unified.

4. **[INFORMATIONAL] Git Remote Not Configured & Local Raw Extraction File Preserved**
   - **Evidence**: `git remote -v` returns empty output; `discovery/http_calls_raw.json` remains git-ignored via `*_raw.json` in [`.gitignore`](../../.gitignore).

---

## 3. SDK Architecture Assessment

### Core Subsystems

| Subsystem | Files | Assessment |
| :--- | :--- | :--- |
| **Client Facade** | [`src/minesweeper_sdk/client.py`](../../src/minesweeper_sdk/client.py) | Clean lifecycle (`__aenter__`/`close`), lazy HTTP session, bounded batch profile lookup (`get_player_profiles`), TTL profile cache, non-secret `diagnostics` and `capabilities`. |
| **Config & Discovery** | [`src/minesweeper_sdk/config.py`](../../src/minesweeper_sdk/config.py) | Resolves repo-root `protocol/` in editable mode and falls back to `_protocol_data/` in installed wheels. |
| **Auth & Session** | [`src/minesweeper_sdk/auth/`](../../src/minesweeper_sdk/auth/) | Serialized via `_auth_lock`; 7-char `device_id` enforced; 2FA challenge preserved across guest socket drops without auto-resubmitting OTPs; `0o600` opt-in session persistence; strict `SessionExpiredError` on `from_session_file()`. |
| **Transport & Roles** | [`src/minesweeper_sdk/transport/`](../../src/minesweeper_sdk/transport/), [`src/minesweeper_sdk/roles/`](../../src/minesweeper_sdk/roles/) | Engine.IO v4 + Socket.IO v5 text framing; per-role `asyncio.Lock` in `RoleManager.connect_role()`; Engine.IO heartbeat timeout enforcement; `SESSION_CLOSED`/`SESSION_INVALID` terminates reconnect loop. |
| **RPC & Validation** | [`src/minesweeper_sdk/rpc/`](../../src/minesweeper_sdk/rpc/), [`src/minesweeper_sdk/schemas/`](../../src/minesweeper_sdk/schemas/) | 6-tier `SafetyClass` gating; `SchemaValidator` prevents silent type coercion and enforces `max_payload_bytes` (`1 MB`); per-node `asyncio.Lock` rate limiter (`125ms` non-game); `PendingRequestTracker` prevents `(node, req_id)` collisions. |
| **Events** | [`src/minesweeper_sdk/events/`](../../src/minesweeper_sdk/events/) | Raw, typed, domain, `all`, and `unknown` subscriptions; idempotent unsubscribe with empty-list cleanup; bounded `stream()` with `"drop_oldest"`, `"drop_newest"`, and `"raise"` overflow policies. |
| **Inspection & CLI** | [`src/minesweeper_sdk/inspection/`](../../src/minesweeper_sdk/inspection/), [`src/minesweeper_sdk/__main__.py`](../../src/minesweeper_sdk/__main__.py) | Backward-compatible `inspect` subcommand plus `info`, `auth status`, `session inspect`, `players search`, `player profile`, `leaderboards online`, `events monitor`. |

### Architecture Findings

1. **[HIGH] Duplicated Table-Pagination & Input-Validation Logic Across Domain Modules**
   - **Evidence**:
     - Identical `limit < 1 or offset < 0 or data_type not in (1, 2, 3)` validation and `TablePage(url=..., rows=..., init_data=..., count=..., position=...)` construction are copy-pasted **7 times** across [`arena.py`](../../src/minesweeper_sdk/domains/arena.py), [`leaderboards.py`](../../src/minesweeper_sdk/domains/leaderboards.py), [`marketplace.py`](../../src/minesweeper_sdk/domains/marketplace.py), and [`quests.py`](../../src/minesweeper_sdk/domains/quests.py).
     - Identical positive-integer validation (`isinstance(x, bool) or not isinstance(x, int) or x < 1`) is repeated in [`client.py`](../../src/minesweeper_sdk/client.py), [`arena.py`](../../src/minesweeper_sdk/domains/arena.py), [`marketplace.py`](../../src/minesweeper_sdk/domains/marketplace.py), [`equipment.py`](../../src/minesweeper_sdk/domains/equipment.py), and [`multiplayer.py`](../../src/minesweeper_sdk/domains/multiplayer.py), while [`leaderboards.py:242-254`](../../src/minesweeper_sdk/domains/leaderboards.py#L242-L254) (`get_stat_aggregate`) and [`equipment.py:92-123`](../../src/minesweeper_sdk/domains/equipment.py#L92-L123) (`get_user_items`, `get_custom_talents_data`) omit it.
     - [`ArenaService.fetch_arena_best_results()`](../../src/minesweeper_sdk/domains/arena.py#L86-L101) omits the `user_id: int | None = None` parameter present on `fetch_arena_table()` and `fetch_quest_table()`.
   - **Remediation**: Extract an internal `_helpers.py` (or `domains/_base.py`) providing shared `_fetch_table_page(...)` and `_require_positive_int(...)` helpers without changing public signatures.

2. **[MEDIUM] `int(resp.payload["count"])` `TypeError` on `null` Count (Fixed in Audit)**
   - **Evidence**: `MarketplaceService.check_success_exchanges()`, `MarketplaceService.check_success_trades()` ([`marketplace.py:256-268`](../../src/minesweeper_sdk/domains/marketplace.py#L256-L268)), and `LeaderboardsService.get_players_online_count()` ([`leaderboards.py:61-66`](../../src/minesweeper_sdk/domains/leaderboards.py#L61-L66)) previously called `int(resp.payload["count"])` whenever `"count"` existed, crashing with `TypeError` if `"count"` was `None` or `bool`.
   - **Action Taken**: Updated all three methods to validate `isinstance(cnt, (int, float)) and not isinstance(cnt, bool)` before casting to `int`, returning `None` otherwise, and added regression tests in [`tests/unit/test_v010_coverage.py`](../../tests/unit/test_v010_coverage.py).

3. **[MEDIUM] `EVENT_DOMAIN_MAP` Missing `11` Catalog Events + Contains `1` Uncataloged Key**
   - **Evidence**: Cross-check of [`src/minesweeper_sdk/events/models.py`](../../src/minesweeper_sdk/events/models.py#L6-L53) against [`protocol/EVENT_CATALOG.json`](../../protocol/EVENT_CATALOG.json) (`47` typed + `9` protocol = `56` total):
     - **Missing (`11`)**: `GameDdosEvent`, `GameLockEvent`, `GameMaintenanceEvent`, `GameNewTicketEvent`, `GameNotFoundEvent`, `GameReloadEvent`, `NotFoundEvent`, `OldVersionEvent`, `PaymentUnavailableEvent`, `StatisticsDisabledEvent`, `TooManyRequestsEvent` (all fall back to `domain="general"`).
     - **Uncataloged key (`1`)**: `"LoadMoreEvent"` is in `EVENT_DOMAIN_MAP` while the catalog defines `"ChatLoadMoreEvent"` (also present).
   - **Remediation**: Verify event origins in `assets/index-1064.js` and map the 11 events explicitly while keeping `"LoadMoreEvent"` if backward compatibility is desired.

4. **[MEDIUM] Hardcoded Version String Duplicated in 3 Locations**
   - **Evidence**: `"0.10.0"` is defined independently in [`pyproject.toml:7`](../../pyproject.toml#L7), [`src/minesweeper_sdk/__init__.py:72`](../../src/minesweeper_sdk/__init__.py#L72), and `DEFAULT_USER_AGENT` in [`src/minesweeper_sdk/config.py:11`](../../src/minesweeper_sdk/config.py#L11).
   - **Remediation**: Derive `DEFAULT_USER_AGENT` from a single package version constant (or `importlib.metadata.version("minesweeper-sdk")` with fallback) and add a version-sync test.

5. **[MEDIUM] Domain Expansion & Typing Gaps**
   - **Evidence**:
     - Adding a new domain service currently requires creating `domains/<name>.py`, exporting in `domains/__init__.py`, wiring on `MinesweeperClient.__init__`, and (for new models) exporting in `__init__.py` — straightforward, but many newer domain methods (`EventsService`, `ShopService`, `QuestsService`, `get_arena_data`, `get_arena_detail`, `get_duel_info`, `get_lobby_data`, `get_pvp_game_data`, `get_trade_detail`, `get_exchange_detail`) return untyped `dict[str, Any] | None` or `Any` because response payloads are not yet backed by saved live payload fixtures.
     - `ClientConfig.protocol_root` defaults cleanly, and `call_rpc` checks `conn.authorized`, but `call_rpc(controller, node=...)` when a role connection is already open on a different `node` reuses the existing role connection rather than switching nodes (only relevant for multi-node `"game"` role).

---

## 4. Protocol Verification Matrix

There is currently a **three-way mismatch** in what "live/runtime verified" means across the repository's artifacts:

| Artifact / Source | Live / Runtime Verified | Runtime Invoked (Timeout) | Static Only | Notes & Evidence Basis |
| :--- | :---: | :---: | :---: | :--- |
| [`evidence/LIVE_VERIFIED/`](../../evidence/LIVE_VERIFIED/README.md) (`raw_capture_redacted.json` + `selective_verification_redacted.json`) | **10** | **2** | **238** | Only tier backed by saved redacted Wire/JSON captures in Git (`5` in Run #2 + `5` in 6s selective run on `main7`). |
| [`protocol/runtime/RPC_VERIFICATION.json`](../../protocol/runtime/RPC_VERIFICATION.json) | **5** | **7** | **238** | Derived strictly from `raw_capture_redacted.json` (Run #2, pre-selective run). |
| [`protocol/analysis/SCHEMA_COVERAGE.json`](../../protocol/analysis/SCHEMA_COVERAGE.json) & [`discovery/inventory.json`](../../discovery/inventory.json) | **10** | **2** | **238** | Combines Run #2 + 6s selective check. |
| [`protocol/controllers/*.json`](../../protocol/controllers/) & `_protocol_data/` (`client.capabilities`) | **40** | **0** | **210** | Manually updated across v0.2.0–v0.4.0 (`30` controllers lack saved redacted raw captures in `evidence/LIVE_VERIFIED/`). |
| [`discovery/COVERAGE_MATRIX.md`](../../discovery/COVERAGE_MATRIX.md) | **53** (`LIVE_VERIFIED`) | — | **38** (`SCHEMA_KNOWN`) + **17** (`IMPLEMENTED`) + **103** (`BLOCKED`) + **13** (`UNSUPPORTED`) | Labels `13+` controllers as `LIVE_VERIFIED` whose `protocol/controllers/*.json` status is still `static-only` and have no saved live capture. |
| [`docs/PROTOCOL_COMPATIBILITY.md`](../PROTOCOL_COMPATIBILITY.md) | **10** | **2** | **238** | Matches `SCHEMA_COVERAGE.json`, conflicts with `40` in `client.capabilities` and `53` in `COVERAGE_MATRIX.md`. |

### Protocol Event Verification
- **Typed events (`47` static)**: `2` live-captured (`ApiEvent`, `ContactsEvent` in [`protocol/runtime/EVENT_VERIFICATION.json`](../../protocol/runtime/EVENT_VERIFICATION.json)); `45` unobserved live (`STATIC_VERIFIED` + `MOCK_VERIFIED` for `authorized`, `session_revoked`, `SkipEvent`, `QuestCompletedEvent`, etc. in `tests/`).
- **Protocol control events (`9` static)**: `6` confirmed in Run #2 (`connect`, `disconnect`, `authorized`, `response`, `request`, `p`; `server_error` also observed in Run #1); `connect_error` (`SESSION_CLOSED`/`SESSION_INVALID`) and `session_revoked` are `MOCK_VERIFIED`.

> **[HIGH] Finding — Confidence Overstatement Without Saved Evidence**:  
> Until redacted request/response evidence is captured and committed under `evidence/LIVE_VERIFIED/`, the `30` controllers marked `runtime-response-verified` in `protocol/controllers/*.json` (without raw captures) and the `13+` additional controllers marked `LIVE_VERIFIED` in `discovery/COVERAGE_MATRIX.md` (while `static-only` in `protocol/controllers/*.json`) violate strict evidence traceability.

---

## 5. Domain Completeness Matrix

Evaluated directly against all `250` controllers in `protocol/controllers/*.json` and the `14` domain services in `src/minesweeper_sdk/domains/` + `client.py` + `auth/`:

| Domain / Service | SDK File | Wrapped RPCs | Protocol `PublicReadOnly` / `SessionScoped` Unwrapped | Mutating / Sensitive / Admin Unwrapped (Intentional Safety Gate) | Verification Boundary & Missing APIs |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **Events** | [`domains/events.py`](../../src/minesweeper_sdk/domains/events.py) | 3 (`GetEventShopDataWS`, `GetAllEventsWS`, `GetConvertLogWS`) | `CheckEventCompensationWS` (`SessionScoped`, `req=null`) | `BuyEventShopSlotWS`, `ChangeEventShopGemWS`, `ChangeEventShopPropertyWS`, `ConvertEventResourceWS`, `StartHauntedFortuneWS`, `LeaveHauntedGameWS`, `GetHauntedBoardsWS`* | `GetEventShopDataWS`, `GetAllEventsWS` in `40`-set (only `GetAllEventsWS` in `raw_capture` as timeout); `GetConvertLogWS` is `STATIC_VERIFIED`/`MOCK_VERIFIED`. Missing typed models (`dict` returns) and `CheckEventCompensationWS`. |
| **Marketplace** | [`domains/marketplace.py`](../../src/minesweeper_sdk/domains/marketplace.py) | 11 (`GetMarketPriceWS`, `GetEstPriceWS`, `GetItemsPriceWS`, `GetEconomyDataWS`, `FetchTradeTableWS`, `FetchExchangeTableWS`, `GetTradeDetailDataWS`, `GetExchangeDetailDataWS`, `CheckExchangesExistWS`, `CheckSuccessExchangesWS`, `CheckSuccessTradesWS`) | `GetBestOfferTradeWS`, `GetNewExchangeDataWS`, `GetNewTradeDataWS`, `GetNftWS`, `FetchNftTableWS` | `Buy*`/`Sell*`/`SaveTradeWS`/`SaveExchangeWS`/`Cancel*`/`SaveNftWS`/`SetExchangesAsViewedWS` | `GetEconomyDataWS`, `GetTradeDetailDataWS`, `GetExchangeDetailDataWS` are `static-only` in `protocol/controllers/`. Missing typed models for detail/valuation payloads and 5 safe read APIs (`GetBestOfferTradeWS`, `GetNew*DataWS`, `GetNftWS`, `FetchNftTableWS`). |
| **Shop** | [`domains/shop.py`](../../src/minesweeper_sdk/domains/shop.py) | 2 (`GetShopDataWS`, `CheckSpecialOffersWS`) | None (`GetWheelDataWS` is in `general`) | `BuyStoreSlotWS`, `ChangeShopGemWS`, `ChangeShopPropertyWS`, `ChangeSpecialOfferProductWS`, `RefreshStoreSlotsWS`, `ToggleStoreLockWS`, `MakeVipPurchaseWS`, `PayWithWalletWS` | `GetShopDataWS` & `CheckSpecialOffersWS` lack saved `LIVE_VERIFIED` raw captures (in `40`-set, `MOCK_VERIFIED`). All mutations blocked by `SafetyClass.STATE_CHANGING` / `SENSITIVE`. |
| **Quests** | [`domains/quests.py`](../../src/minesweeper_sdk/domains/quests.py) | 2 (`GetQuestsWS`, `FetchQuestTableWS`) | `GetGlobalQuestPositionsWS`, `GetSendFriendQuestDataWS` (`SessionScoped`) | `CollectQuestWS`, `ReplaceQuestWS`, `DowngradeQuestWS`, `ParticipateInGlobalQuestWS`, `SendFriendQuestWS`, `DeleteFriendQuestWS`, `Accept/Decline/ReplaceClubQuestWS`, `UpdateAllowFriendQuestsWS` | `GetQuestsWS` is in `10`-set (`LIVE_VERIFIED` capture); `FetchQuestTableWS` in `40`-set. Missing `GetGlobalQuestPositionsWS` & `GetSendFriendQuestDataWS` plus typed quest models. |
| **Arena** | [`domains/arena.py`](../../src/minesweeper_sdk/domains/arena.py) | 5 (`CheckActiveArenaWS`, `FetchArenaTableWS`, `GetArenaDataWS`, `GetArenaDetailDataWS`, `FetchArenaBestResultTableWS`) | `CheckArenaFinishedWS` (`SessionScoped`) | `StartArenaWS`, `FinishArenaWS`, `RetryArenaWS`, `AbortArenaWS` (`StateChanging`) | `CheckActiveArenaWS` in `10`-set; `GetArenaDataWS` timed out in Run #2/selective (`runtime-invoked`); `GetArenaDetailDataWS` is `static-only`. Missing `CheckArenaFinishedWS` and `user_id` arg on `fetch_arena_best_results()`. |
| **Player** | [`domains/player.py`](../../src/minesweeper_sdk/domains/player.py) + `client.py` | 2 (`SearchUserWS`, `GetUserDetailDataWS`) | `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`, `FetchUserWorthTableWS`, `FetchLevelStatTableWS`, `GetRecapWS`, `GetWorthGraphDataWS` | `UpdateProfileWS` (`Sensitive`), `UpdateUserStorageWS`, `UpdateRecapWS` | Maturest typed surface (`PlayerSearchResult`, `PlayerProfile`, `PlayerStatistics`, `SeasonStatistics`, `PlayerComparison`). Both RPCs in `40`-set (not `10`-set). Missing `FetchUserResult*`, `GetWorthGraphDataWS`, `GetRecapWS`. |
| **Inventory / Equipment** | [`domains/equipment.py`](../../src/minesweeper_sdk/domains/equipment.py) | 9 (`GetEquipmentDataWS`, `GetTalentsDataWS`, `GetTalentPointsTableWS`, `GetMercySystemWS`, `GetEqQualityWS`, `GetUserItemsWS`, `GetCustomTalentsDataWS`, `GetSkillPointsTableWS`, `GetCustomTalentDetailDataWS`) | `GetBurnDataWS` (partly equipment/general) | `EquipItemWS`, `UnequipItemWS`, `UpgradeItemWS`, `BoostItemWS`, `DisassembleItemWS`, `BurnItemWS`, `SaveTalentsWS`, `ResetTalentsWS`, `SaveCustomTalentsWS`, `UpgradeCustomTalentWS`, `DisenchantCustomTalentWS`, `ExchangeTalentCoinWS` | `GetTalentsDataWS` in `10`-set; `GetEquipmentDataWS`, `GetTalentPointsTableWS`, `GetMercySystemWS` in `40`-set; `GetEqQualityWS`, `GetUserItemsWS`, `GetCustomTalentsDataWS`, `GetSkillPointsTableWS`, `GetCustomTalentDetailDataWS` are `static-only` in `protocol/controllers/`. |
| **Authentication & Account** | [`auth/`](../../src/minesweeper_sdk/auth/) + [`domains/account.py`](../../src/minesweeper_sdk/domains/account.py) | 6 (`SignInWS`, `User2faWS`, `GetUserInfoWS`, `GetSessionsWS`, `GetWalletDataWS`, plus HTTP `/authorize`) | None (`account` / `auth`) | `TerminateSessionWS`, `ChangePasswordWS`, `DeleteAccountWS`, `SendPasswordResetEmailWS`, `UsePasswordResetHashWS`, `UseAuthCodeWS`, `RegisterWS`, `LogOutWS`, `CreateInvoiceWS`, `CheckPaidInvoiceWS`, `CancelWithdrawalWS`, `UnlinkSocialAccountWS` | HTTP `/authorize` guest bootstrap is `LIVE_VERIFIED`; `SignInWS` + `User2faWS` + `GetSessionsWS` + `GetWalletDataWS` are `static-only` + `MOCK_VERIFIED` (live test opt-in skipped without credentials). |
| **Leaderboards** | [`domains/leaderboards.py`](../../src/minesweeper_sdk/domains/leaderboards.py) | 13 | `FetchUserWorthTableWS` etc. (see Player) | None | `GetRanksTableWS`, `GetHofTableWS` in `10`-set; `GetPlayersOnlineMapWS`, `GetServersStatsWS`, `CheckMaintenanceWS`, `GetStatAggregateWS`, `GetRewardsTableWS`, `CheckSeasonRewardWS` are `static-only` in `protocol/controllers/`. |
| **Championship** | [`domains/championship.py`](../../src/minesweeper_sdk/domains/championship.py) | 3 (`GetAllChampsWS`, `GetChampArenaDataWS`, `CheckChampRewardWS`) | `CheckChampRewardIssuedWS`, `FetchChampBestResultTableWS`, `GetChampLobbiesWS` | None | `GetAllChampsWS` in `40`-set; `GetChampArenaDataWS`, `CheckChampRewardWS` are `static-only`. Missing 3 safe read RPCs. |
| **Multiplayer** | [`domains/multiplayer.py`](../../src/minesweeper_sdk/domains/multiplayer.py) | 5 (`GetPvpDataWS`, `GetActiveDuelWS`, `GetDuelInfoWS`, `GetLobbyDataWS`, `GetPvpGameDataWS`) | `CheckPvpSeasonRewardWS`, `GetGameSeriesWS` | `CreateLobbyWS`, `JoinQueueWS`, `LeaveQueueWS`, `ActualiseQueueWS`, `ObserveDuelWS`, `QuitDuelWS`, `WatchGameWS`, `UnwatchGameWS` | `GetPvpDataWS`, `GetActiveDuelWS` in `10`-set; `GetDuelInfoWS`, `GetLobbyDataWS`, `GetPvpGameDataWS` are `static-only`. |
| **Gameplay** | [`domains/gameplay.py`](../../src/minesweeper_sdk/domains/gameplay.py) | 2 (`GetDifficultyWS`, `GetMinesLimitWS`) | `GetWatchersWS` (`role="game"`) | `StartGameWS`, `StartGame2WS`, `ClickWS`, `Click2WS`, `GameCommandWS`, `GameCommand2WS`, `JoinGameWS`, `LeaveGameWS`, `GetGameStateWS` (`Unknown`/`StateChanging`) | Metadata only; active board play on `game` role is intentionally not exposed. |
| **Help** | [`domains/help.py`](../../src/minesweeper_sdk/domains/help.py) | 2 (`GetHelpPageWS`, `GetGuidesWS`) | None | `VoteGuideWS` (`StateChanging`) | Both RPCs in `10`-set (`LIVE_VERIFIED` captures). |
| **Chat** | [`domains/chat.py`](../../src/minesweeper_sdk/domains/chat.py) | 1 (`GetContactsWS`) | `LoadMoreWS` (`role="chat"`), `FetchChatMessageTableWS` (`role="main"`) | `InitChatWS`, `SendMessageWS`, `ViewChannelWS`, `CreateChannelWS`, `CloseChannelWS`, `BlockUserWS`, `UnblockUserWS`, `ReportChatAbuseWS`, etc. | `GetContactsWS` in `10`-set (`LIVE_VERIFIED` capture + `ContactsEvent`). |

---

## 6. Test, QA & Packaging Assessment

### Test Suite & Coverage
Executed after final audit fixes via `python3 -m pytest -q --cov=src/minesweeper_sdk --cov-report=term-missing`:
- **Result**: **62 passed, 1 skipped** (`tests/integration/test_auth_live_optin.py` skipped when `MSW_TEST_USERNAME` / `MSW_TEST_PASSWORD` are unset).
- **Total Line Coverage**: **88%** (`2576` statements, `307` missed).
- **Lowest-Coverage Modules**:
  - [`src/minesweeper_sdk/__main__.py`](../../src/minesweeper_sdk/__main__.py): **63%** (`67/179` missed — live CLI subcommands `auth status --session-file`, `session inspect --live`, `players search`, `player profile`, `leaderboards online`, `events monitor`, and `inspect --list-controllers` / `--search` lack mock CLI tests).
  - [`src/minesweeper_sdk/transport/http.py`](../../src/minesweeper_sdk/transport/http.py): **70%** (`10/33` missed — `ping()`, HTTP non-200 error, invalid content-type, and `ClientError` branches untested directly).
  - [`src/minesweeper_sdk/rpc/registry.py`](../../src/minesweeper_sdk/rpc/registry.py): **77%** (`6/26` missed — `list_all()` filters for `category` / `safe_only` / `search` untested).
  - [`src/minesweeper_sdk/transport/websocket.py`](../../src/minesweeper_sdk/transport/websocket.py): **79%** (`35/165` missed — reconnect failure/backoff loop and binary/error frame branches partially uncovered).

### Lint, Type-Checking & Compatibility
- **Python Compatibility**: `requires-python = ">=3.14"` in [`pyproject.toml`](../../pyproject.toml). Uses Python `3.11+` `StrEnum`, `3.10+` `X | Y` unions, and `3.14` runtime (`3.14.10` verified). No `3.14`-exclusive syntax forces `>=3.14` technically, though `aiohttp>=3.14,<4` is specified in `pyproject.toml`.
- **`ruff check src/`**: **48 findings** (primarily `I001` unsorted imports, `RUF022` unsorted `__all__` in `__init__.py`, `UP041` `asyncio.TimeoutError` -> `TimeoutError`, `BLE001` blind `Exception` catches in `transport/websocket.py`, `S110` `try/except/pass`, `PYI041` `int | float` redundant with `float`). Repo-wide `ruff check src/ tests/ examples/ scripts/`: **96 findings** (includes `EXE001` shebang without `+x` on `scripts/*.py` and unused variables in `scripts/`).
- **`mypy`**: `mypy 2.4.1 (compiled: no)` crashed with `error: INTERNAL ERROR` on Termux Python `3.14.10`. This is a **toolchain/environment failure**, not a confirmed type error in `src/minesweeper_sdk`.
- **CI/CD**: **Missing** (no `.github/workflows/*.yml` or other CI config).

### Packaging & Distribution (`wheel` / `sdist`)
- `python3 -m build --no-isolation` succeeds cleanly:
  - `dist/minesweeper_sdk-0.10.0-py3-none-any.whl` (`264K`)
  - `dist/minesweeper_sdk-0.10.0.tar.gz` (`83K`)
- Wheel bundles all `250` `controllers/*.json` and `3` catalog JSONs under `minesweeper_sdk/_protocol_data/protocol/`.
- Verified isolated installation outside the repository (`pip install --no-deps --target <tmp>`) initializes `MinesweeperClient().capabilities` (`250` controllers, `92` safe, `40` runtime-verified, `47` typed events, `9` protocol events) and runs `minesweeper-sdk inspect`.
- **Packaging Gap**: `inspect_frames()` in [`OfflineProtocolInspector`](../../src/minesweeper_sdk/inspection/protocol_inspector.py#L37-L49) requires `protocol/runtime/FRAME_INVENTORY.json` from the repository checkout; wheels do not bundle `FRAME_INVENTORY.json` (so `minesweeper-sdk inspect --frames` only works from a repo checkout or explicit `--root`, which should either be documented clearly or raise a friendly CLI message).

---

## 7. Technical Debt Inventory

1. **Protocol evidence reconciliation debt**: `30` controllers marked `runtime-response-verified` in `protocol/controllers/*.json` and `13+` additional controllers marked `LIVE_VERIFIED` in `discovery/COVERAGE_MATRIX.md` lack saved redacted raw JSON captures in `evidence/LIVE_VERIFIED/`, while `RPC_VERIFICATION.json`, `SCHEMA_COVERAGE.json`, `inventory.json`, and `docs/PROTOCOL_COMPATIBILITY.md` still reflect `10`.
2. **Duplicated domain table & ID validation boilerplate**: 7 identical `TablePage` implementations and repeated `bool`/`int < 1` guards across `domains/` and `client.py`.
3. **Untyped domain return payloads**: Newer read-only endpoints return `dict[str, Any] | None` instead of typed dataclasses (partially intentional until live response schemas are captured, to avoid guessing fields).
4. **CLI & HTTP transport test gaps**: `__main__.py` (`63%`) and `transport/http.py` (`70%`) are under-tested compared to `rpc/` (`94-95%`) and `auth/session.py` (`94%`).
5. **Linting / formatting & CI absence**: No `[tool.ruff]` config in `pyproject.toml`, 48 `ruff` issues in `src/`, and no GitHub Actions workflow.
6. **Version constant drift risk**: `"0.10.0"` repeated in `pyproject.toml`, `__init__.py`, and `config.py`.

---

## 8. Prioritized Remediation Roadmap

### Phase 1 — Immediate / Pre-Release Hygiene (P0–P1)
1. **Add CI workflow (`.github/workflows/ci.yml`)**: Run `pytest`, `ruff check`, `python -m build`, isolated wheel smoke test, and `scripts/validate_{repo,protocol,runtime}.py` on Python `3.14` (and evaluate `3.12`/`3.13` support if `aiohttp` constraint allows).
2. **Reconcile protocol verification tiers & build scripts**:
   - Either capture and commit redacted live responses under `evidence/LIVE_VERIFIED/` for the `30`+`13` public read-only controllers, **or** downgrade uncaptured controllers cleanly so `evidence/LIVE_VERIFIED/`, `protocol/runtime/RPC_VERIFICATION.json`, `protocol/controllers/*.json`, `discovery/COVERAGE_MATRIX.md`, and `docs/PROTOCOL_COMPATIBILITY.md` report consistent, evidence-backed counts.
   - Update `scripts/build_protocol_catalog.py` and `scripts/build_and_validate.py` so they never strip `discovery/inventory.json` or regress `protocol/controllers/*.json`.
3. **Fix `ruff` findings & add `[tool.ruff]` in `pyproject.toml`**: Clean up import sorting, `__all__` sorting, `TimeoutError`, and narrow exception handling in `transport/websocket.py`.

### Phase 2 — SDK Maintainability & Test Hardening (P1–P2)
4. **Extract internal domain helpers (`src/minesweeper_sdk/domains/_helpers.py`)**: Deduplicate `_fetch_table_page()` and `_require_positive_int()`, add `user_id` parameter parity to `ArenaService.fetch_arena_best_results()`, and apply positive-int validation consistently in `get_stat_aggregate()`, `get_user_items()`, and `get_custom_talents_data()`.
5. **Raise CLI & HTTP coverage above 85%**: Add mock-based unit tests for `minesweeper-sdk` CLI subcommands (`__main__.py`), `HttpBootstrapClient` (`ping`, HTTP errors, non-JSON responses), and `ControllerRegistry.list_all()` filters.
6. **Synchronize `EVENT_DOMAIN_MAP` & version constant**: Verify and map the 11 missing catalog events in `events/models.py`; unify `DEFAULT_USER_AGENT` with `__version__`.

### Phase 3 — Domain Expansion & Production Polish (P2–P3)
7. **Wrap remaining safe read-only controllers with live-verified typed models**: Prioritize high-value unwrapped `PublicReadOnly`/`SessionScoped` APIs in Marketplace (`GetBestOfferTradeWS`, `GetNewTradeDataWS`, `GetNewExchangeDataWS`, `FetchNftTableWS`), Championship (`GetChampLobbiesWS`, `CheckChampRewardIssuedWS`, `FetchChampBestResultTableWS`), Quests (`GetGlobalQuestPositionsWS`, `GetSendFriendQuestDataWS`), Events (`CheckEventCompensationWS`), and Arena (`CheckArenaFinishedWS`) — only adding typed models after capturing real responses.
8. **Verify `mypy --strict` in standard Linux CI**: Confirm zero type errors across `src/minesweeper_sdk` outside Termux's broken `mypy 2.4.1` build.
