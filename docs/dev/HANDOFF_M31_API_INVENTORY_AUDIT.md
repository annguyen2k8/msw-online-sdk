# Handoff - Full API Inventory, Registry Sync & Audit Baseline (M31)

## Scope & Baseline

- **Milestone**: M31 (Phase 1 of 4: Inventory -> Read-Only + Runtime Evidence -> Events & Protocol -> Write API Review)
- **Canonical protocol baseline**: build `1064` (`250` WS controllers, `11` HTTP endpoints, `47` typed events, `9` protocol events)
- **Branch**: `feat/m31-api-inventory-and-audit` (branched from `chore/sdk-codebase-cleanup` @ `497c775`; PR `#1` and `msw-market-agent` pin untouched)
- **Source artifacts**: [EVIDENCE_REGISTRY.json](../../evidence/EVIDENCE_REGISTRY.json), [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md), [API_INVENTORY_AUDIT.json](../../discovery/API_INVENTORY_AUDIT.json)
- **Generator**: [audit_api_inventory.py](../../scripts/audit_api_inventory.py) and [build_evidence_registry.py](../../scripts/build_evidence_registry.py)

## 1. Registry Sync Fix

Updated `_find_sdk_controllers()` in [build_evidence_registry.py](../../scripts/build_evidence_registry.py) to scan only real RPC wrapper modules (`src/minesweeper_sdk/client.py`, `src/minesweeper_sdk/domains/*.py`, `src/minesweeper_sdk/auth/*.py`) with both single- and double-quote matching. Added `pipeline_files` via `_find_pipeline_referenced_controllers()` for passive references in `evidence_pipeline/` and `profile_integration.py`.

- Resolved 3 drifted M19 controllers (`FetchUserWorthTableWS`, `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`): now correctly marked `sdk_implemented=true` and `IMPLEMENTED` in [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md).
- Reconciled summary counts: `sdk_implemented=68`, `LIVE_VERIFIED=40` (`capture_available=10`), `IMPLEMENTED=28`, `SCHEMA_KNOWN=41`, `BLOCKED=125`, `UNSUPPORTED=16`, `mock_verified=77`.

## 2. Controller Breakdown (250 Total, Build 1064)

| SafetyClass | Total | SDK Implemented | Live Verified | Capture Saved |
| :--- | ---: | ---: | ---: | ---: |
| `PublicReadOnly` | 73 | 54 | 28 | 4 |
| `SessionScoped` | 19 | 12 | 12 | 6 |
| `StateChanging` | 74 | 0 | 0 | 0 |
| `Sensitive` | 21 | 2 | 0 | 0 |
| `Administrative` | 47 | 0 | 0 | 0 |
| `Unknown` | 16 | 0 | 0 | 0 |

- **By role**: `chat`=13, `game`=9, `hint`=1, `main`=222, `watcher`=5
- **By communication class**: `event-subscription`=3, `fire-and-forget`=22, `request-response`=225
- **By mapping completeness**: `complete`=226, `partial`=24 (partial: `expression`=10, `table_query_object`=14)
- **By category**: `auth_and_account`=18, `chat`=13, `competitive_and_events`=40, `economy_and_payments`=63, `gameplay`=9, `general`=50, `hints`=1, `moderation_and_admin`=27, `profiles_and_leaderboards`=24, `spectator_and_queue`=5

## 3. HTTP Endpoints Inventory (11 Endpoints)

| ID | Method | Path | Auth | SDK Coverage | SDK Files |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `http-home` | `GET` | `/` | `False` | `covered` | src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/client.py |
| `http-spa-fallback` | `GET` | `/<spa-route>` | `False` | `not_needed` | - |
| `http-authorize` | `GET` | `/authorize` | `False` | `covered` | src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/auth/authorization.py |
| `http-ping-root` | `GET` | `/ping` | `False` | `covered` | src/minesweeper_sdk/transport/http.py |
| `http-ping-subdomain` | `GET` | `/ping` | `False` | `covered` | src/minesweeper_sdk/transport/http.py, src/minesweeper_sdk/server_selection.py |
| `http-socketio-polling` | `GET/POST` | `/mine-websocket/` | `False` | `covered_ws_only` | src/minesweeper_sdk/transport/websocket.py, src/minesweeper_sdk/roles/connection.py |
| `http-robots` | `GET` | `/robots.txt` | `False` | `static_only` | - |
| `http-sitemap` | `GET` | `/sitemap.xml` | `False` | `static_only` | - |
| `http-manifest` | `GET` | `/img/manifest/en.webmanifest` | `False` | `static_only` | - |
| `http-browserconfig` | `GET` | `/img/icons2/browserconfig.xml` | `False` | `static_only` | - |
| `http-static-bundles` | `GET` | `/js/*-1064.js, /css/styles-1064.css` | `False` | `static_baseline_1064` | src/minesweeper_sdk/profile_metadata_catalog.en-1064.json |

## 4. Unwrapped Safe Controllers (26 Total: 19 PublicReadOnly, 7 SessionScoped)

| Controller | Safety | Role | Comm | Completeness | Request Fields | Wave | Risk | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `CheckArenaFinishedWS` | `SessionScoped` | `main` | `request-response` | `complete` | `arenaId` | `caution` | `side_effect_caution` | Called alongside FinishArenaWS when gameNumber >= r.games; do not auto-invoke on live account. |
| `CheckChampRewardIssuedWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `-` | `2C` | `safe_read` | Returns boolean isIssued flag. |
| `CheckEventCompensationWS` | `SessionScoped` | `main` | `request-response` | `complete` | `-` | `caution` | `side_effect_caution` | Callback receives {comp} and opens compensation dialog; do not auto-invoke on live account. |
| `CheckPvpSeasonRewardWS` | `SessionScoped` | `main` | `request-response` | `complete` | `-` | `caution` | `side_effect_caution` | Callback receives {pvpSeasonReward, operation} and opens reward dialog; do not auto-invoke. |
| `FetchChampBestResultTableWS` | `PublicReadOnly` | `main` | `request-response` | `partial` | `-` | `2B` | `safe_read` | Paginated table (partial schema). |
| `FetchChatMessageTableWS` | `PublicReadOnly` | `main` | `request-response` | `partial` | `-` | `2B` | `safe_read` | Paginated table (partial schema). |
| `FetchLevelStatTableWS` | `PublicReadOnly` | `main` | `request-response` | `partial` | `-` | `2B` | `safe_read` | Paginated table (partial schema). |
| `FetchNftTableWS` | `PublicReadOnly` | `main` | `request-response` | `partial` | `-` | `2B` | `safe_read` | Paginated table (partial schema). |
| `GetBestOfferTradeWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `itemPrice, itemType` | `2A` | `safe_read` | Best offer price lookup. |
| `GetBurnDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `itemType` | `2A` | `safe_read` | Item burn preview/metadata. |
| `GetChampLobbiesWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `champId` | `2C` | `safe_read` | Championship lobbies lookup. |
| `GetEmcDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `-` | `2A` | `safe_read` | EMC overview data. |
| `GetGameSeriesWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `category, gameId` | `2C` | `safe_read` | Game series lookup. |
| `GetGlobalQuestPositionsWS` | `SessionScoped` | `main` | `request-response` | `complete` | `globalQuestId, isLimit` | `2C` | `safe_read` | Session-scoped global quest ranks. |
| `GetHauntedBoardsWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `champId` | `2C` | `safe_read` | Haunted event boards lookup. |
| `GetInitiationDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `-` | `2A` | `safe_read` | Static/public initiation metadata. |
| `GetNewExchangeDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `buyerId` | `2A` | `safe_read` | New exchange buyer metadata. |
| `GetNewTradeDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `category` | `2A` | `safe_read` | New trade category metadata. |
| `GetNftWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `isUpdate, userId` | `2A` | `caution_flag` | Default isUpdate=False; isUpdate=True may refresh/mutate backend token cache. |
| `GetRatesGraphDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `currency, dateFrom, item` | `2A` | `safe_read` | Market item/currency rates time series. |
| `GetRecapWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `userId, year` | `2A` | `safe_read` | Annual user recap lookup. |
| `GetSendFriendQuestDataWS` | `SessionScoped` | `main` | `request-response` | `complete` | `friendId` | `2C` | `safe_read` | Session-scoped friend quest preview. |
| `GetWatchersWS` | `PublicReadOnly` | `game` | `fire-and-forget` | `complete` | `g` | `2C` | `event_driven` | role=game fire-and-forget; server emits GameWatchersEvent. |
| `GetWheelDataWS` | `SessionScoped` | `main` | `request-response` | `complete` | `initRender` | `2C` | `safe_read` | Session-scoped wheel state lookup. |
| `GetWorthGraphDataWS` | `PublicReadOnly` | `main` | `request-response` | `complete` | `currency, dateFrom, userId` | `2A` | `safe_read` | Account/user net-worth time series. |
| `LoadMoreWS` | `SessionScoped` | `chat` | `fire-and-forget` | `complete` | `channelId, fromMessageId` | `2C` | `event_driven` | role=chat fire-and-forget; server emits ChatLoadMoreEvent. |

### Side-Effect Caution List (Do Not Blindly Auto-Invoke in Phase 2)

- `CheckArenaFinishedWS`: called alongside `FinishArenaWS` when `gameNumber >= r.games` in `assets/index-1064.js`.
- `CheckSeasonRewardWS`, `CheckPvpSeasonRewardWS`, `CheckChampRewardWS`, `CheckEventCompensationWS`: callbacks receive `{operation}` / `{reward}` / `{comp}` and open reward dialogs.
- `GetTradeDetailDataWS(visit=True)`: sends `tradeDetailVisit=True`.
- `GetNftWS(isUpdate=True)`: sends `isUpdate=True` (default wrapper to `False`).

## 5. Wrapped `static-only` Controllers (28 Total) & Capture Gaps

- **30/40** `LIVE_VERIFIED` controllers currently lack saved redacted captures in `evidence/LIVE_VERIFIED/`.
- **28** SDK-wrapped controllers remain `static-only`:

| Controller | Safety | Role | Verification Bucket | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `CheckChampRewardWS` | `PublicReadOnly` | `main` | `side_effect_caution` | Opens reward dialog; skip live auto-invoke until confirmed read-only. |
| `CheckMaintenanceWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `CheckSeasonRewardWS` | `PublicReadOnly` | `main` | `side_effect_caution` | Callback receives {operation}; skip live auto-invoke until confirmed read-only. |
| `FetchUserResultMyTableWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `FetchUserResultNewsTableWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `FetchUserWorthTableWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetArenaDetailDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetChampArenaDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetConvertLogWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetCustomTalentDetailDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetCustomTalentsDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetDuelInfoWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetEconomyDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetEqQualityWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetExchangeDetailDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetLobbyDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetPlayersOnlineMapWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetPvpGameDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetRewardsTableWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetServersStatsWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetSessionsWS` | `PublicReadOnly` | `main` | `authenticated_read_only` | Requires authenticated session; redact IPs. |
| `GetSkillPointsTableWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetStatAggregateWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetTradeDetailDataWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetUserItemsWS` | `PublicReadOnly` | `main` | `public_or_guest_eligible` | Safe read-only candidate for Phase 2 live capture. |
| `GetWalletDataWS` | `PublicReadOnly` | `main` | `authenticated_read_only` | Requires authenticated session guard. |
| `SignInWS` | `Sensitive` | `main` | `auth_mutating_excluded` | Excluded from read-only verification. |
| `User2faWS` | `Sensitive` | `main` | `auth_mutating_excluded` | Excluded from read-only verification. |

## 6. Audit of 16 `Unknown` Safety Controllers

Static inspection of `assets/index-1064.js` shows 4 read/bootstrap/sync candidates and 12 state-changing/financial controllers (classified `Unknown` solely due to prefix heuristics in [loader.py](../../src/minesweeper_sdk/schemas/loader.py)):

| Controller | Role | Bucket | Reclassification Candidate | Fields | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `AnalyseBoardWS` | `hint` | `read_bootstrap_sync_candidate` | `PublicReadOnly/SessionScoped` | `gameId` | Hint-role board analyzer request; does not mutate game state. |
| `ChangeEventShopGemWS` | `main` | `state_changing_or_financial` | `StateChanging` | `slotId, mod` | Event shop slot mutation. |
| `ChangeEventShopPropertyWS` | `main` | `state_changing_or_financial` | `StateChanging` | `slotId, mod` | Event shop slot mutation. |
| `ChangeLobbyWS` | `main` | `state_changing_or_financial` | `StateChanging` | `code, champId, champSlot` | Modifies championship lobby assignment. |
| `ChangeShopGemWS` | `main` | `state_changing_or_financial` | `StateChanging` | `slotId, mod` | Shop slot mutation. |
| `ChangeShopPropertyWS` | `main` | `state_changing_or_financial` | `StateChanging` | `slotId, mod` | Shop slot mutation. |
| `ChangeSpecialOfferProductWS` | `main` | `state_changing_or_financial` | `StateChanging` | `specialOfferId, product` | Special offer product mutation. |
| `ConfirmExchangeWS` | `main` | `state_changing_or_financial` | `StateChanging` | `exchangeData` | High-risk financial mutation; Unknown only because prefix 'Confirm' is absent from loader heuristics. |
| `DeleteFriendQuestWS` | `main` | `state_changing_or_financial` | `StateChanging` | `questId` | Deletes a friend quest. |
| `DowngradeQuestWS` | `main` | `state_changing_or_financial` | `StateChanging` | `questId` | Downgrades a quest tier. |
| `GameClickWS` | `game` | `state_changing_or_financial` | `StateChanging` | `expression` | role=game fire-and-forget; submits board click. |
| `InitBillingWS` | `main` | `read_bootstrap_sync_candidate` | `SessionScoped` | `-` | Billing dialog bootstrap read; null request payload. Verify side-effects before wrapping. |
| `InitChatWS` | `chat` | `read_bootstrap_sync_candidate` | `SessionScoped` | `generalChannels, needNotesChannel` | role=chat fire-and-forget bootstrap; server pushes InitChatEvent. |
| `MakeVipPurchaseWS` | `main` | `state_changing_or_financial` | `StateChanging` | `coins, itemType, itemAmount, slotId, isDiscount` | High-risk VIP shop purchase mutation. |
| `NewGameWS` | `game` | `state_changing_or_financial` | `StateChanging` | `expression` | role=game fire-and-forget; starts a new gameplay session. |
| `SyncLobbyStateWS` | `main` | `read_bootstrap_sync_candidate` | `PublicReadOnly/SessionScoped` | `code` | skipRateLimit=True lobby state poll. |

## 7. Events & Protocol Audit (Phase 3 Inputs)

- **Typed events**: `47` total (`2` confirmed: `ApiEvent`, `ContactsEvent`; `45` unobserved; `0` with payload schemas in [EVENT_CATALOG.json](../../protocol/EVENT_CATALOG.json)).
- **Typed subclasses in `events/models.py`**: `AuthorizedEvent`, `SessionRevokedEvent`, `ContactsEvent`.
- **Protocol events**: `9` total (`6` confirmed; unobserved: `connect_error`, `server_error`, `session_revoked`).
- **Domain map drift**: missing from catalog: `LoadMoreEvent`, `client_version_changed`; missing from map: none.
- **Confirmed Phase 3 defects**:
  - **EV-1**: 4 synthetic SDK events (client_version_changed, server_selection_changed, server_selection_apply_failed, server_selection_failover) are missing from EventRegistry and get dispatched as UnknownPushEvent(domain='unknown').
  - **EV-2**: EVENT_DOMAIN_MAP contains typo 'LoadMoreEvent' (catalog name is 'ChatLoadMoreEvent') and omits server_selection_* events.
  - **EV-3**: RoleConnection._handle_packet() does not dispatch 'connect_error' or 'disconnect' to EventDispatcher.
- **SchemaValidator limits**: `expression` payloads are unchecked; missing required keys on `object` requests are not enforced; `14` `Fetch*TableWS` + `10` expression-arg controllers remain `partial`.

## 8. Live Production Build Drift (Build 1089 vs Baseline 1064)

- Observed `2026-12-29` via `read-only GET https://minesweeper.online/ and /js/index-1089.js`.
- Controllers: `250` -> `254` (`+4` added, `0` removed, `0` role changes).
- Typed events: `47` -> `47` (`+0` added, `0` removed).
- Added controllers in build `1089`:
  - `AdminGetSameIpsWS` (`role=main`, candidate `Administrative`): Moderation/admin duplicate-IP lookup; permanently excluded from SDK wrappers.
  - `GetAllTalentsWS` (`role=main`, candidate `PublicReadOnly`): Paginated talents catalog lookup observed in index-1089.js.
  - `GetGuessesWS` (`role=hint`, candidate `PublicReadOnly`): Hint/analyzer guess breakdown for a gameId observed in index-1089.js.
  - `GetWinChanceWS` (`role=hint`, candidate `PublicReadOnly`): Hint/analyzer win probability lookup for a gameId observed in index-1089.js.
- **Policy**: Keep canonical protocol/ at build 1064 (250 controllers) during Phases 1-2 so existing invariants and msw-market-agent remain green; coordinate build-1089 catalog refresh in Phase 3.

## 9. Minor Core SDK Edge Cases Logged for Phase 2

- `src/minesweeper_sdk/domains/marketplace.py` (Phase 2): str(p.get('itemType', item_type)) and str(p.get('coinClass', coin_class)) coerce JSON null to 'None'.
- `src/minesweeper_sdk/auth/session.py` (Phase 2): Numeric isinstance(..., (int, float)) checks do not exclude bool.
- `src/minesweeper_sdk/auth/post_2fa.py` (Phase 2): isinstance(..., int) checks do not exclude bool.
- `src/minesweeper_sdk/domains/account.py` (Phase 2): session_id isinstance(sid, (int, float)) check does not exclude bool.
- `src/minesweeper_sdk/domains/leaderboards.py` (Phase 2): count and maintenance_time isinstance(..., (int, float)) checks do not exclude bool.
- `src/minesweeper_sdk/server_selection.py` (Phase 2): lat/lon/distanceFactor/cnDistanceFactor isinstance(..., (int, float)) checks do not exclude bool.

## Next Milestone

- **Phase 2 (M32)**: Expand read-only wrappers (Waves 2A/2B/2C, excluding side-effect caution endpoints), fix logged `None`/`bool` edge cases, widen `evidence_pipeline/` beyond profile endpoints, and run opt-in read-only live verification with redacted captures.
