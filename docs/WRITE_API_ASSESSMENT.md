# Write API Assessment & Safety Policy v2 Architecture Spec (M34)

> **Status:** Complete (offline static/protocol audit, build `1089` catalog + `assets/index-1064.js`).
> **No live write calls were executed.** Machine-readable artifact: [WRITE_API_ASSESSMENT.json](../discovery/WRITE_API_ASSESSMENT.json).
> Generated deterministically by [audit_write_apis.py](../scripts/audit_write_apis.py).

## 1. Executive Summary & 254-Controller Safety Posture

Phase 4 (M34) eliminates all `Unknown` safety classifications across the canonical `254`-controller protocol catalog, assigns every non-read controller to a granular `WriteRiskTier`, and documents Safety Policy v2 gating semantics matching [write_policy.py](../src/minesweeper_sdk/write_policy.py) and [models.py](../src/minesweeper_sdk/models.py).

| SafetyClass | Policy v1 (Before M34) | Policy v2 (M34) | Delta | Notes |
|---|---:|---:|---:|---|
| `PublicReadOnly` | 76 | 78 | +2 | Adds `AnalyseBoardWS`, `SyncLobbyStateWS` |
| `SessionScoped` | 19 | 21 | +2 | Adds `InitBillingWS`, `InitChatWS` |
| `StateChanging` | 74 | 86 | +12 | Adds 12 former `Unknown` mutators |
| `Sensitive` | 21 | 21 | 0 | 19 `sensitive_account` + `SendMessageWS` + `DeleteAccountWS` |
| `Administrative` | 48 | 48 | 0 | All 48 hard-denied (`permanently_forbidden`) |
| `Unknown` | 16 | 0 | -16 | **Eliminated** |
| **Total** | **254** | **254** | **0** | **99 safe read/session; 155 non-read** |

### Non-Read Risk Tier Summary (155 Controllers)

| Risk Tier | Count | `StateChanging` | `Sensitive` | `Administrative` | Retry-Safe | Recommended Status |
|---|---:|---:|---:|---:|---:|---|
| `high_risk_financial` | 32 | 32 | 0 | 0 | 0 | `unexposed_gated_allowlist_only` |
| `gameplay_and_progression` | 36 | 35 | 1 | 0 | 0 | `unexposed_opt_in_tier` |
| `low_risk_state` | 19 | 19 | 0 | 0 | 9 | `unexposed_opt_in_tier` |
| `sensitive_account` | 19 | 0 | 19 | 0 | 0 | `restricted_auth_and_billing_boundary` |
| `permanently_forbidden` | 49 | 0 | 1 | 48 | 0 | `permanently_blocked` |

## 2. Reclassification Record: 16 Former `Unknown` Controllers

All 16 controllers previously left `Unknown` by legacy v1 prefix heuristics (documented in [HANDOFF_M31_API_INVENTORY_AUDIT.md](dev/HANDOFF_M31_API_INVENTORY_AUDIT.md) and [API_INVENTORY_AUDIT.json](../discovery/API_INVENTORY_AUDIT.json)) are now explicitly classified based on static inspection of [index-1064.js](../assets/index-1064.js) and `protocol/controllers/*.json`:

- **12 -> `StateChanging`** (`high_risk_financial`: 7, `gameplay_and_progression`: 5)
- **2 -> `PublicReadOnly`** (`AnalyseBoardWS`, `SyncLobbyStateWS`)
- **2 -> `SessionScoped`** (`InitBillingWS`, `InitChatWS`)

| Controller | v1 Class | M34 `SafetyClass` | Risk Tier | Role | Request Fields | Rationale |
|---|---|---|---|---|---|---|
| `AnalyseBoardWS` | `Unknown` | `PublicReadOnly` | `read_only` | `hint` | `gameId` | role=hint read-only board analyzer; returns {gameId, hint, lastClick} without mutating board state. |
| `ChangeEventShopGemWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `mod`, `slotId` | Mutates an event shop slot gem configuration; prefix 'Change' was missing from v1 heuristics. |
| `ChangeEventShopPropertyWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `mod`, `slotId` | Mutates an event shop slot property configuration; prefix 'Change' was missing from v1 heuristics. |
| `ChangeLobbyWS` | `Unknown` | `StateChanging` | `gameplay_and_progression` | `main` | `champId`, `champSlot`, `code`, `state` | Mutates championship lobby slot assignment; prefix 'Change' was missing from v1 heuristics. |
| `ChangeShopGemWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `mod`, `slotId` | Mutates a shop slot gem configuration; prefix 'Change' was missing from v1 heuristics. |
| `ChangeShopPropertyWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `mod`, `slotId` | Mutates a shop slot property configuration; prefix 'Change' was missing from v1 heuristics. |
| `ChangeSpecialOfferProductWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `product`, `specialOfferId` | Mutates selected product within a special offer; prefix 'Change' was missing from v1 heuristics. |
| `ConfirmExchangeWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `exchangeData` | Finalizes a P2P coin/item exchange; prefix 'Confirm' was missing from v1 heuristics. |
| `DeleteFriendQuestWS` | `Unknown` | `StateChanging` | `gameplay_and_progression` | `main` | `questId` | Deletes a friend quest; prefix 'Delete' (non-account) was missing from v1 heuristics. |
| `DowngradeQuestWS` | `Unknown` | `StateChanging` | `gameplay_and_progression` | `main` | `questId` | Downgrades an active quest tier; prefix 'Downgrade' was missing from v1 heuristics. |
| `GameClickWS` | `Unknown` | `StateChanging` | `gameplay_and_progression` | `game` | *(none / null)* | role=game fire-and-forget command that submits board click actions. |
| `InitBillingWS` | `Unknown` | `SessionScoped` | `read_only` | `main` | *(none / null)* | Session-scoped billing dialog bootstrap returning rates, user balances, bonuses, and special offers. |
| `InitChatWS` | `Unknown` | `SessionScoped` | `read_only` | `chat` | `generalChannels`, `needNotesChannel` | role=chat fire-and-forget bootstrap; server responds with InitChatEvent for the active session. |
| `MakeVipPurchaseWS` | `Unknown` | `StateChanging` | `high_risk_financial` | `main` | `coins`, `isDiscount`, `itemAmount`, `itemType`, `slotId` | Executes a VIP shop purchase spending currency/coins; prefix 'Make' was missing from v1 heuristics. |
| `NewGameWS` | `Unknown` | `StateChanging` | `gameplay_and_progression` | `game` | *(none / null)* | role=game fire-and-forget command that starts a new game session. |
| `SyncLobbyStateWS` | `Unknown` | `PublicReadOnly` | `read_only` | `main` | `code` | skipRateLimit=True lobby state poll returning {lobby, player1InGame, player2InGame}. |

## 3. Dedicated Marketplace & Trading Write Assessment

This section directly addresses the gaps identified in `msw-market-agent/docs/SELL_API_RESEARCH.md` across all 7 marketplace and P2P exchange mutating controllers. **Note:** No controller is named `Sell*`; `SaveTradeWS` is the listing-creation/update candidate invoked from `SellingDialog`. Unlike the earlier 2026-12-03 research note, companion read endpoints `GetNewTradeDataWS` and `GetBestOfferTradeWS` are now `runtime-response-verified` in `protocol/controllers/` (see [HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md](dev/HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md)).

### Trading & Exchange Controller Matrix

| Controller | `SafetyClass` | Risk Tier | Runtime | Request Fields | Reversibility | Retry-Safe | Observed Response (Static) |
|---|---|---|---|---|---|---|---|
| [`BuyTradeWS`](../protocol/controllers/BuyTradeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `amount`, `bestOffer`, `expectedPrice`, `tradeId` | `irreversible` | `False` | {isSuccess, bestOfferError?} |
| [`SaveTradeWS`](../protocol/controllers/SaveTradeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `amount`, `itemType`, `price` | `partially_reversible` | `False` | {newTrade, delay} |
| [`CancelTradeWS`](../protocol/controllers/CancelTradeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `tradeId` | `partially_reversible` | `False` | callback ignored in client |
| [`CollectTradeWS`](../protocol/controllers/CollectTradeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `tradeId` | `irreversible` | `False` | callback ignored in client (triggers refresh) |
| [`SaveExchangeWS`](../protocol/controllers/SaveExchangeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `buyerCoins`, `buyerId`, `buyerItems`, `exchangeId`, `sellerCoins`, `sellerItems` | `partially_reversible` | `False` | {exchangeId} |
| [`CancelExchangeWS`](../protocol/controllers/CancelExchangeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `exchangeId` | `partially_reversible` | `False` | {exchangeId} at @858678 |
| [`ConfirmExchangeWS`](../protocol/controllers/ConfirmExchangeWS.json) | `StateChanging` | `high_risk_financial` | `static-only` | `exchangeData` | `irreversible` | `False` | {exchangeWasChanged, isQuestListFull, exchangeId} |

### Detailed Semantics, Reversibility & Idempotency Notes

- **`BuyTradeWS`** (`assets/index-1064.js@275813 (bestOffer=!0 auto-buy) and @283720 (direct buy)`): Executes a market purchase against an active trade listing (or best-offer match). **Idempotency:** Not retry-safe. expectedPrice protects against price slippage, not duplicate purchases of remaining quantity. **Reversibility:** Irreversible once settled; coins and items transfer immediately to the counterparty.
- **`SaveTradeWS`** (`assets/index-1064.js@261693 (SellingDialog)`): Creates or updates a listing inside SellingDialog. Still static-only; fee rules, limits, and full create-vs-update semantics are not runtime-verified. **Idempotency:** Not retry-safe. No client idempotency key; repeated submission may create duplicate listings or modify active quantity. **Reversibility:** Partially reversible via CancelTradeWS only while unfilled; matched units cannot be undone.
- **`CancelTradeWS`** (`assets/index-1064.js@261912 (SellingDialog) and @293323 (market list)`): Cancels an active trade listing identified by tradeId. **Idempotency:** Not retry-safe. Server behavior on duplicate cancel or fill-vs-cancel race is unverified. **Reversibility:** Partially reversible in policy metadata (relisting requires a new SaveTradeWS, without guaranteed queue position or fill equivalence).
- **`CollectTradeWS`** (`assets/index-1064.js@293252 (#collect_btn_{tradeId})`): Collects/settles proceeds or items from a completed trade. **Idempotency:** Not retry-safe. No runtime contract against duplicate settlement calls. **Reversibility:** Irreversible settlement action.
- **`SaveExchangeWS`** (`assets/index-1064.js@860276 (#exchange_save_btn)`): Creates or updates a direct P2P exchange offer specifying seller/buyer coins and items. **Idempotency:** Not retry-safe. Submitting with empty/new exchangeId may create duplicate P2P exchange offers. **Reversibility:** Partially reversible via CancelExchangeWS before counterparty confirmation.
- **`CancelExchangeWS`** (`assets/index-1064.js@268348 and @858678 (exchange_sure_cancel dialog)`): Cancels a pending P2P exchange offer. **Idempotency:** Not retry-safe. Cancel-vs-confirm race behavior is unverified. **Reversibility:** Partially reversible in policy metadata (a new offer must be recreated via SaveExchangeWS; counterparty approval resets).
- **`ConfirmExchangeWS`** (`assets/index-1064.js@859188 (exchange_sure_confirm dialog)`): Former Unknown controller (prefix 'Confirm' absent from v1 heuristics); now explicitly StateChanging / high_risk_financial. Finalizes a P2P exchange using an optimistic-concurrency exchangeData snapshot. **Idempotency:** Not retry-safe. Server returns exchangeWasChanged if mutated concurrently, but no client idempotency key exists. **Reversibility:** Irreversible once confirmed; coins and items transfer immediately between seller and buyer.

### ConfirmExchangeWS Reclassification Highlight

`ConfirmExchangeWS` was previously `Unknown` under Safety Policy v1 solely because the prefix `Confirm` was absent from the loader heuristic list. In M34 it is explicitly reclassified to `StateChanging` / `high_risk_financial` (`irreversible`, `retry_safe=False`). It passes the full `exchangeData` snapshot for optimistic concurrency (`exchangeWasChanged`) but provides no client idempotency key.

### Seven Mandatory Preconditions Before Any Future Write Wrapper

1. Runtime-verified request/response semantics in a controlled, authorized environment (including direction, fees, limits, and full error payloads).
2. Explicit user confirmation token plus a mandatory dry_run / confirm two-step workflow.
3. Safety Policy v2 gating: allow_financial_writes=True AND explicit per-controller membership in WritePolicyConfig.allowed_controllers (disabled by default).
4. Duplicate-submit protection: protocol idempotency key if supported, otherwise a local dedupe lock with a recent-submit cache (never auto-retry).
5. Structured, redacted audit logging via WritePolicyConfig.audit_hook (request summary, response status, timestamp, non-secret session fingerprint).
6. Explicit error taxonomy covering validation, auth, RPC failure, timeout, rate limit, insufficient balance, slippage, and concurrent modification.
7. Rollback and compensation awareness: do not assume automatic reversibility; handle partial fills, stale exchangeData snapshots, and non-atomic failures explicitly.

## 4. Assessment by Risk Tier (All 155 Non-Read Controllers)

### 4.1 `high_risk_financial` (32 Controllers)

Marketplace trades, P2P exchanges, wallet/VIP purchases, item destruction/crafting, shop slot mutations, and randomized spending (SpinWheelWS). Disabled by default and never enabled by tier flag alone.

- **Recommended SDK status:** `unexposed_gated_allowlist_only`
- **Required gates:** `WritePolicyConfig.allow_financial_writes=True`, `WritePolicyConfig.allowed_controllers explicit controller name`, `no_auto_retry`, `dry_run_and_confirm_recommended`, `audit_hook_recommended`

| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |
|---|---|---|---|---|---|---|
| `BoostItemWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BurnItemWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyEssenceWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyEventShopSlotWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyGameHintWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyStoreSlotWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyTalentCoinsWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `BuyTalentSlotWS` | `main` | `StateChanging` | `request-response` | `null` | `irreversible` | `False` |
| `BuyTradeWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `CancelExchangeWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `CancelTradeWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `ChangeEventShopGemWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `ChangeEventShopPropertyWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `ChangeShopGemWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `ChangeShopPropertyWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `ChangeSpecialOfferProductWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `CollectTradeWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `ConfirmExchangeWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `DisassembleItemWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `DisenchantCustomTalentWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `ExchangeTalentCoinWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `GenerateCustomTalentWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `GenerateTokenWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `MakeVipPurchaseWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `PayWithWalletWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `RefreshStoreSlotsWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `ResetTalentsWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `SaveExchangeWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `SaveTradeWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `SpinWheelWS` | `main` | `StateChanging` | `request-response` | `null` | `irreversible` | `False` |
| `UpgradeCustomTalentWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `UpgradeItemWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |

### 4.2 `gameplay_and_progression` (36 Controllers)

Active gameplay inputs, arena/duel/lobby mutations, quests, equipment/talents/NFT loadouts, haunted event actions, and chat/social moderation actions (including SendMessageWS, which remains SafetyClass.Sensitive).

- **Recommended SDK status:** `unexposed_opt_in_tier`
- **Required gates:** `WritePolicyConfig.allow_gameplay_and_progression=True`, `no_auto_retry`, `audit_hook_recommended`

| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |
|---|---|---|---|---|---|---|
| `BlockUserWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `False` |
| `ChangeLobbyWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `CloseChannelWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `CollectDailyLoginRewardWS` | `main` | `StateChanging` | `request-response` | `null` | `irreversible` | `False` |
| `CollectQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `CollectSentFriendQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `CreateChannelWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `partially_reversible` | `False` |
| `CreateLobbyWS` | `main` | `StateChanging` | `request-response` | `expression` | `partially_reversible` | `False` |
| `DeleteFriendQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `DowngradeQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `EnterGameWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `EquipItemWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `FinishArenaWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `GameClickWS` | `game` | `StateChanging` | `fire-and-forget` | `expression` | `partially_reversible` | `False` |
| `JoinGameWS` | `game` | `StateChanging` | `fire-and-forget` | `object` | `partially_reversible` | `False` |
| `LeaveGameWS` | `game` | `StateChanging` | `fire-and-forget` | `null` | `irreversible` | `False` |
| `LeaveHauntedGameWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `NewGameWS` | `game` | `StateChanging` | `fire-and-forget` | `expression` | `partially_reversible` | `False` |
| `ParticipateInGlobalQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `QuitDuelWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `RemoveMessageWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `ReplaceClubQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `ReplaceQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `ReportChatAbuseWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `ReportFailWS` | `game` | `StateChanging` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `ReportUserAbuseWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `RequestHintWS` | `game` | `StateChanging` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `SaveCustomTalentsWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `SaveNftWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `SaveTalentsWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `SendFriendQuestWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `SendMessageWS` | `chat` | `Sensitive` | `fire-and-forget` | `object` | `irreversible` | `False` |
| `StartArenaWS` | `main` | `StateChanging` | `request-response` | `object` | `partially_reversible` | `False` |
| `StartHauntedFortuneWS` | `main` | `StateChanging` | `request-response` | `object` | `irreversible` | `False` |
| `UnblockUserWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `False` |
| `UnequipItemWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |

### 4.3 `low_risk_state` (19 Controllers)

Favorites, read/viewed markers, UI preferences, storage/recap updates, promo/view telemetry, queue/watch toggles, and guide voting. Only the 9 idempotent preference/marker controllers are marked retry_safe=True.

- **Recommended SDK status:** `unexposed_opt_in_tier`
- **Required gates:** `WritePolicyConfig.allow_low_risk_state=True`, `audit_hook_recommended`

| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |
|---|---|---|---|---|---|---|
| `ActualiseQueueWS` | `watcher` | `StateChanging` | `event-subscription` | `null` | `reversible` | `False` |
| `CancelWatchWS` | `watcher` | `StateChanging` | `request-response` | `null` | `reversible` | `False` |
| `JoinQueueWS` | `watcher` | `StateChanging` | `event-subscription` | `object` | `reversible` | `False` |
| `LeaveQueueWS` | `watcher` | `StateChanging` | `event-subscription` | `null` | `reversible` | `False` |
| `MarkMessageWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `True` |
| `ObserveDuelWS` | `game` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `False` |
| `SetChannelFavoriteWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `True` |
| `SetExchangesAsViewedWS` | `main` | `StateChanging` | `request-response` | `null` | `reversible` | `True` |
| `SetFriendFavoriteWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `True` |
| `StartWatchWS` | `watcher` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `ToggleHintWS` | `game` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `False` |
| `ToggleStoreLockWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `TrackPromoWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `TrackViewWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `False` |
| `UpdateAllowFriendQuestsWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `True` |
| `UpdateRecapWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `True` |
| `UpdateUserStorageWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `True` |
| `ViewChannelWS` | `chat` | `StateChanging` | `fire-and-forget` | `object` | `reversible` | `True` |
| `VoteGuideWS` | `main` | `StateChanging` | `request-response` | `object` | `reversible` | `True` |

### 4.4 `sensitive_account` (19 Controllers)

Authentication, 2FA, profile updates, auth codes, social account linking, session termination, password resets, invoices, withdrawals, and anti-cheat state verification. (Note: SignInWS and User2faWS exist solely on the dedicated auth path.)

- **Recommended SDK status:** `restricted_auth_and_billing_boundary`
- **Required gates:** `explicit_security_boundary`, `no_auto_retry`, `secret_redaction`, `never_expose_as_default_write_tool`

| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |
|---|---|---|---|---|---|---|
| `CancelWithdrawalWS` | `main` | `Sensitive` | `request-response` | `object` | `partially_reversible` | `False` |
| `CheckPaidInvoiceWS` | `main` | `Sensitive` | `fire-and-forget` | `null` | `unknown` | `False` |
| `CheckPasswordResetHashWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |
| `CreateInvoiceWS` | `main` | `Sensitive` | `request-response` | `object` | `irreversible` | `False` |
| `CreateWithdrawalWS` | `main` | `Sensitive` | `request-response` | `object` | `irreversible` | `False` |
| `GetAuthCodeWS` | `main` | `Sensitive` | `request-response` | `null` | `unknown` | `False` |
| `GetInvoiceDetailDataWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |
| `GetInvoicesWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |
| `GetSocialAccountsWS` | `main` | `Sensitive` | `request-response` | `null` | `unknown` | `False` |
| `GetWithdrawalDetailDataWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |
| `SendPasswordResetEmailWS` | `main` | `Sensitive` | `request-response` | `expression` | `irreversible` | `False` |
| `SignInWS` | `main` | `Sensitive` | `request-response` | `expression` | `unknown` | `False` |
| `TerminateSessionWS` | `main` | `Sensitive` | `request-response` | `expression` | `irreversible` | `False` |
| `UnlinkSocialAccountWS` | `main` | `Sensitive` | `request-response` | `object` | `irreversible` | `False` |
| `UpdateProfileWS` | `main` | `Sensitive` | `request-response` | `object` | `partially_reversible` | `False` |
| `UseAuthCodeWS` | `main` | `Sensitive` | `request-response` | `expression` | `irreversible` | `False` |
| `UsePasswordResetHashWS` | `main` | `Sensitive` | `request-response` | `expression` | `irreversible` | `False` |
| `User2faWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |
| `VerifyGameStateWS` | `main` | `Sensitive` | `request-response` | `object` | `unknown` | `False` |

### 4.5 `permanently_forbidden` (49 Controllers: 48 Administrative + DeleteAccountWS)

All 48 Administrative/moderation controllers plus DeleteAccountWS (49 total). Hard-denied unconditionally under Safety Policy v2.

- **Recommended SDK status:** `permanently_blocked`
- **Required gates:** `hard_denied_in_write_policy`, `not_overridable_by_allow_unsafe`, `not_overridable_by_allowed_controllers`

| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |
|---|---|---|---|---|---|---|
| `AdminAddChatBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminAddChatIpBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminAddPremiumWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminAddRoyaleIpWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminAddWebsiteIpBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminCancelAccountDeletionWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminCancelExchangesWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminClearAntiCheatLogWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminDeleteGameWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminDeleteRoyaleIpWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminExchangeBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminExchangeUnbanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetAntiCheatLogWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetChatBansWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetDataWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetDeviceDataWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetEloDataWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetIpDataWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetMarketLogWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetParametersWS` | `main` | `Administrative` | `request-response` | `null` | `unknown` | `False` |
| `AdminGetRoyaleIpsWS` | `main` | `Administrative` | `request-response` | `null` | `unknown` | `False` |
| `AdminGetSameDevicesWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetSameIpsWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetTalentStatsWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminGetTeamMembersWS` | `main` | `Administrative` | `request-response` | `null` | `unknown` | `False` |
| `AdminGetUsernameChangelogsWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminMakePaymentWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminMakeTransferWS` | `main` | `Administrative` | `request-response` | `expression` | `unknown` | `False` |
| `AdminMarketBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminMarketUnbanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminRejectWithdrawalWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminRemoveChatIpBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminRemoveShadowWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminRemoveWebsiteIpBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminReportWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminResetLoginMethodsWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminResetPasswordWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminResetPublicInfoWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminResetTalentsWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminResetUsernameWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminSetParameterWS` | `main` | `Administrative` | `request-response` | `expression` | `unknown` | `False` |
| `AdminSetShadowWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminSuccessWithdrawalWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AdminUndoDisenchantWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `AprilBanWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `ChangeHiddenModeWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `DeleteAccountWS` | `main` | `Sensitive` | `request-response` | `null` | `irreversible` | `False` |
| `ReportGameAbuseWS` | `main` | `Administrative` | `request-response` | `object` | `unknown` | `False` |
| `VerifyGmWS` | `main` | `Administrative` | `request-response` | `null` | `unknown` | `False` |

## 5. Side-Effect Caution Reads & Caution-Flag Read Parameters

### 5.1 Five `side_effect_caution` Read-Like `Check*` Endpoints

These 5 endpoints retain read-like `SafetyClass` classifications (`PublicReadOnly` or `SessionScoped`) in the catalog, but static inspection of `assets/index-1064.js` shows reward/completion dialog or settlement hooks. Under Safety Policy v2 they are tagged `WriteRiskTier.SIDE_EFFECT_CAUTION` and must not be auto-invoked during live read-only sweeps.

| Controller | `SafetyClass` | Role | Request Fields | Static Evidence | Caution Reason |
|---|---|---|---|---|---|
| [`CheckArenaFinishedWS`](../protocol/controllers/CheckArenaFinishedWS.json) | `SessionScoped` | `main` | `arenaId` | `assets/index-1064.js@529700 (skipRateLimit=True, limitedFunctionality=True)` | Called alongside FinishArenaWS when gameNumber >= r.games; may trigger arena completion state or UI settlement. |
| [`CheckChampRewardWS`](../protocol/controllers/CheckChampRewardWS.json) | `PublicReadOnly` | `main` | *(none / null)* | `assets/index-1064.js@803440 (ChampRewardDialog)` | Callback receives {reward} and opens ChampRewardDialog; may alter unclaimed championship reward state. |
| [`CheckEventCompensationWS`](../protocol/controllers/CheckEventCompensationWS.json) | `SessionScoped` | `main` | *(none / null)* | `assets/index-1064.js@488796 (EventCompensationDialog)` | Callback receives {comp} and opens EventCompensationDialog; server may mark compensation checked/issued. |
| [`CheckPvpSeasonRewardWS`](../protocol/controllers/CheckPvpSeasonRewardWS.json) | `SessionScoped` | `main` | *(none / null)* | `assets/index-1064.js@510232 (PvpSeasonRewardDialog, skipRateLimit=True)` | Callback receives {pvpSeasonReward, operation} and opens PvpSeasonRewardDialog; may finalize reward issuance. |
| [`CheckSeasonRewardWS`](../protocol/controllers/CheckSeasonRewardWS.json) | `PublicReadOnly` | `main` | *(none / null)* | `assets/index-1064.js@913564 (SeasonRewardDialog, skipRateLimit=True)` | Callback receives {operation} and opens SeasonRewardDialog; may mark or issue season reward state. |

### 5.2 Two Caution-Flag Read Parameters

| Controller | SDK Param | Protocol Field | Safe Default | Caution Value | Static Evidence | Reason & Policy |
|---|---|---|---|---|---|---|
| [`GetTradeDetailDataWS`](../protocol/controllers/GetTradeDetailDataWS.json) | `visit` | `tradeDetailVisit` | `False` | `True` | `assets/index-1064.js@276909 (tradeDetailVisit:!0 on detail view) vs @279779 (tradeDetailVisit:!1 on buy dialog)` | Setting tradeDetailVisit=True may increment backend view counters or mark the listing as visited; default to False for read-only inspection. Keep default visit=False in read-only SDK wrappers. |
| [`GetNftWS`](../protocol/controllers/GetNftWS.json) | `isUpdate` | `isUpdate` | `False` | `True` | `assets/index-1064.js@1090475 (r70(!1) default; r20 updates tokens when isUpdate is truthy)` | Setting isUpdate=True triggers token refresh/update handling and may mutate backend cached NFT token state. Keep default isUpdate=False in read-only SDK wrappers. |

## 6. Explicit Policy Decision (Safety Policy v2)

- **Keep ALL mutating domain wrappers unexposed by default.** Neither the SDK domain services nor downstream MCP servers should expose `StateChanging`, `Sensitive`, or `Administrative` mutators as default callable tools.
- **Opt-in only per controller via `WritePolicyConfig` (`Safety Policy v2`).** Callers must explicitly construct a `WritePolicyConfig` in [write_policy.py](../src/minesweeper_sdk/write_policy.py) with the narrowest required tier flag:
  - `low_risk_state`: `allow_low_risk_state=True`
  - `gameplay_and_progression`: `allow_gameplay_and_progression=True`
  - `high_risk_financial`: `allow_financial_writes=True` **AND** explicit controller name in `allowed_controllers` (tier flag alone is insufficient)
- **Hard-denied unconditionally:** All `48 Administrative` controllers plus `DeleteAccountWS` (`49` total) are `permanently_forbidden` and cannot be bypassed via `allowed_controllers` or `allow_unsafe=True`.
- **Dry-run & auditability:** Use `dry_run=True` and `audit_hook` on `WritePolicyConfig` before enabling any controlled write experiment.
- **No automatic retries on non-idempotent writes:** Only the `9` idempotent `low_risk_state` preference/marker controllers carry `retry_safe=True`; all financial, trading, gameplay, and sensitive controllers are `retry_safe=False`.

## 7. Related Artifacts

- [WRITE_API_ASSESSMENT.json](../discovery/WRITE_API_ASSESSMENT.json) — machine-readable per-controller assessment (155 non-read + 16 reclassified + 5 caution reads + 2 caution flags)
- [API_INVENTORY_AUDIT.json](../discovery/API_INVENTORY_AUDIT.json) — full 254-controller M31 inventory baseline
- [write_policy.py](../src/minesweeper_sdk/write_policy.py) — Safety Policy v2 runtime enforcement module
- [HANDOFF_M31_API_INVENTORY_AUDIT.md](dev/HANDOFF_M31_API_INVENTORY_AUDIT.md) — original 16 `Unknown` safety audit
- [HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md](dev/HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md) — build `1089` protocol sync
