# Minesweeper SDK — Full Protocol & Feature Coverage Matrix

Auto-generated from canonical `protocol/controllers/*.json` and `evidence/EVIDENCE_REGISTRY.json`.

## Summary

- **Total Controllers**: **254**
- **LIVE_VERIFIED (`runtime_response_verified`)**: **74** (`70` with saved captures in `evidence/LIVE_VERIFIED/`, `4` verified in `protocol/controllers/*.json` without raw capture)
- **IMPLEMENTED (SDK-wrapped, `static-only` protocol)**: **24**
- **SCHEMA_KNOWN (unwrapped safe or complete-schema)**: **18**
- **BLOCKED (gated by `SafetyClass`)**: **138**
- **UNSUPPORTED (`Unknown` safety class)**: **0**

| Controller | Category | Role | Safety | Request Schema | Response Schema | Classification | Priority | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ActualiseQueueWS` | spectator_and_queue | `watcher` | `StateChanging` | `null` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `AdminAddChatBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminAddChatIpBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminAddPremiumWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminAddRoyaleIpWS` | competitive_and_events | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminAddWebsiteIpBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminCancelAccountDeletionWS` | auth_and_account | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminCancelExchangesWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminClearAntiCheatLogWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminDeleteGameWS` | auth_and_account | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminDeleteRoyaleIpWS` | auth_and_account | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminExchangeBanWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminExchangeUnbanWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetAntiCheatLogWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetChatBansWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetDataWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetDeviceDataWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetEloDataWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetIpDataWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetMarketLogWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetParametersWS` | moderation_and_admin | `main` | `Administrative` | `null` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetRoyaleIpsWS` | competitive_and_events | `main` | `Administrative` | `null` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetSameDevicesWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetSameIpsWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetTalentStatsWS` | profiles_and_leaderboards | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetTeamMembersWS` | moderation_and_admin | `main` | `Administrative` | `null` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminGetUsernameChangelogsWS` | profiles_and_leaderboards | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminMakePaymentWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminMakeTransferWS` | moderation_and_admin | `main` | `Administrative` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminMarketBanWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminMarketUnbanWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminRejectWithdrawalWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminRemoveChatIpBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminRemoveShadowWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminRemoveWebsiteIpBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminReportWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminResetLoginMethodsWS` | auth_and_account | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminResetPasswordWS` | auth_and_account | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminResetPublicInfoWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminResetTalentsWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminResetUsernameWS` | profiles_and_leaderboards | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminSetParameterWS` | moderation_and_admin | `main` | `Administrative` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminSetShadowWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminSuccessWithdrawalWS` | economy_and_payments | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AdminUndoDisenchantWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `AnalyseBoardWS` | hints | `hint` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `AprilBanWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `BlockUserWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BoostItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BurnItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyEssenceWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyEventShopSlotWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyGameHintWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyStoreSlotWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyTalentCoinsWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyTalentSlotWS` | economy_and_payments | `main` | `StateChanging` | `null` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `BuyTradeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CancelExchangeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CancelTradeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CancelWatchWS` | spectator_and_queue | `watcher` | `StateChanging` | `null` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CancelWithdrawalWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `ChangeEventShopGemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ChangeEventShopPropertyWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ChangeHiddenModeWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `ChangeLobbyWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ChangeShopGemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ChangeShopPropertyWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ChangeSpecialOfferProductWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CheckActiveArenaWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckArenaFinishedWS` | competitive_and_events | `main` | `SessionScoped` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P1 | Safe SessionScoped RPC not yet wrapped in domain service |
| `CheckChampRewardIssuedWS` | competitive_and_events | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckChampRewardWS` | competitive_and_events | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `CheckEventCompensationWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `SCHEMA_KNOWN` | P1 | Safe SessionScoped RPC not yet wrapped in domain service |
| `CheckExchangesExistWS` | economy_and_payments | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckMaintenanceWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckPaidInvoiceWS` | economy_and_payments | `main` | `Sensitive` | `null` | `SkipEvent\|None` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `CheckPasswordResetHashWS` | auth_and_account | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `CheckPvpSeasonRewardWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `SCHEMA_KNOWN` | P1 | Safe SessionScoped RPC not yet wrapped in domain service |
| `CheckSeasonRewardWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `CheckSpecialOffersWS` | general | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckSuccessExchangesWS` | economy_and_payments | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CheckSuccessTradesWS` | economy_and_payments | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `CloseChannelWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CollectDailyLoginRewardWS` | auth_and_account | `main` | `StateChanging` | `null` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CollectQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CollectSentFriendQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CollectTradeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ConfirmExchangeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CreateChannelWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CreateInvoiceWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `CreateLobbyWS` | competitive_and_events | `main` | `StateChanging` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `CreateWithdrawalWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `DeleteAccountWS` | auth_and_account | `main` | `Sensitive` | `null` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `DeleteFriendQuestWS` | auth_and_account | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `DisassembleItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `DisenchantCustomTalentWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `DowngradeQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `EnterGameWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `EquipItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ExchangeTalentCoinWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `FetchArenaBestResultTableWS` | competitive_and_events | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchArenaTableWS` | competitive_and_events | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchBestResultTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Runtime-response-verified in protocol/controllers (no raw capture saved) |
| `FetchChampBestResultTableWS` | competitive_and_events | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchChatMessageTableWS` | general | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `FetchExchangeTableWS` | economy_and_payments | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchLevelStatTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchNftTableWS` | economy_and_payments | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchPlayersOnlineTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchQuestTableWS` | competitive_and_events | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Runtime-response-verified in protocol/controllers (no raw capture saved) |
| `FetchTradeTableWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchUserResultMyTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `FetchUserResultNewsTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchUserStatTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FetchUserWorthTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `table_query_object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `FinishArenaWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `GameClickWS` | gameplay | `game` | `StateChanging` | `expression` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `GenerateCustomTalentWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `GenerateTokenWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `GetActiveDuelWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetAllChampsWS` | competitive_and_events | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetAllEventsWS` | competitive_and_events | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Runtime-response-verified in protocol/controllers (no raw capture saved) |
| `GetAllTalentsWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetArenaDataWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetArenaDetailDataWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetAuthCodeWS` | auth_and_account | `main` | `Sensitive` | `null` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `GetBestOfferTradeWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetBurnDataWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetChampArenaDataWS` | competitive_and_events | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetChampLobbiesWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetContactsWS` | chat | `chat` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetConvertLogWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetCustomTalentDetailDataWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetCustomTalentsDataWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetDifficultyWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetDuelInfoWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetEconomyDataWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetEmcDataWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetEqQualityWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetEquipmentDataWS` | economy_and_payments | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetEstPriceWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetEventShopDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetExchangeDetailDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetGameSeriesWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetGlobalQuestPositionsWS` | competitive_and_events | `main` | `SessionScoped` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetGuessesWS` | hints | `hint` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetGuidesWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetHauntedBoardsWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetHelpPageWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetHofTableWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetInitiationDataWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetInvoiceDetailDataWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `GetInvoicesWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `GetItemsPriceWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Runtime-response-verified in protocol/controllers (no raw capture saved) |
| `GetLobbyDataWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetMarketPriceWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetMercySystemWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetMinesLimitWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetNewExchangeDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetNewTradeDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetNftWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetPlayersOnlineCountWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetPlayersOnlineMapWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetPvpDataWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetPvpGameDataWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetQuestsWS` | competitive_and_events | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetRanksTableWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetRatesGraphDataWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetRecapWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetRewardsTableWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetScoresTableWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetSendFriendQuestDataWS` | competitive_and_events | `main` | `SessionScoped` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetServersStatsWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetSessionsWS` | auth_and_account | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetShopDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetSkillPointsTableWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetSocialAccountsWS` | auth_and_account | `main` | `Sensitive` | `null` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `GetStatAggregateWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetTalentPointsTableWS` | general | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetTalentsDataWS` | general | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetTradeDetailDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetUserDetailDataWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetUserInfoWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetUserItemsWS` | economy_and_payments | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetWalletDataWS` | economy_and_payments | `main` | `PublicReadOnly` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetWatchersWS` | gameplay | `game` | `PublicReadOnly` | `object` | `SkipEvent\|None` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `GetWheelDataWS` | general | `main` | `SessionScoped` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetWinChanceWS` | hints | `hint` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `GetWithdrawalDetailDataWS` | economy_and_payments | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `GetWorthGraphDataWS` | general | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `InitBillingWS` | general | `main` | `SessionScoped` | `null` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `InitChatWS` | chat | `chat` | `SessionScoped` | `object` | `SkipEvent\|None` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `JoinGameWS` | gameplay | `game` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `JoinQueueWS` | spectator_and_queue | `watcher` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `LeaveGameWS` | gameplay | `game` | `StateChanging` | `null` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `LeaveHauntedGameWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `LeaveQueueWS` | spectator_and_queue | `watcher` | `StateChanging` | `null` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `LoadMoreWS` | chat | `chat` | `SessionScoped` | `object` | `SkipEvent\|None` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `MakeVipPurchaseWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `MarkMessageWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `NewGameWS` | gameplay | `game` | `StateChanging` | `expression` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ObserveDuelWS` | gameplay | `game` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ParticipateInGlobalQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `PayWithWalletWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `QuitDuelWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `RefreshStoreSlotsWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `RemoveMessageWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ReplaceClubQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ReplaceQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ReportChatAbuseWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ReportFailWS` | gameplay | `game` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ReportGameAbuseWS` | moderation_and_admin | `main` | `Administrative` | `object` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `ReportUserAbuseWS` | profiles_and_leaderboards | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `RequestHintWS` | gameplay | `game` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ResetTalentsWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SaveCustomTalentsWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SaveExchangeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SaveNftWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SaveTalentsWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SaveTradeWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SearchUserWS` | profiles_and_leaderboards | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `LIVE_VERIFIED` | P0 | Live capture & response verified in evidence/LIVE_VERIFIED/ |
| `SendFriendQuestWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SendMessageWS` | chat | `chat` | `Sensitive` | `object` | `SkipEvent\|None` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `SendPasswordResetEmailWS` | auth_and_account | `main` | `Sensitive` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Sensitive RPC; gated behind allow_unsafe_controllers |
| `SetChannelFavoriteWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SetExchangesAsViewedWS` | economy_and_payments | `main` | `StateChanging` | `null` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SetFriendFavoriteWS` | profiles_and_leaderboards | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SignInWS` | general | `main` | `Sensitive` | `expression` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `SpinWheelWS` | general | `main` | `StateChanging` | `null` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `StartArenaWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `StartHauntedFortuneWS` | profiles_and_leaderboards | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `StartWatchWS` | spectator_and_queue | `watcher` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `SyncLobbyStateWS` | competitive_and_events | `main` | `PublicReadOnly` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `TerminateSessionWS` | auth_and_account | `main` | `Sensitive` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Sensitive RPC; gated behind allow_unsafe_controllers |
| `ToggleHintWS` | gameplay | `game` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `ToggleStoreLockWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `TrackPromoWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `TrackViewWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UnblockUserWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UnequipItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UnlinkSocialAccountWS` | auth_and_account | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `UpdateAllowFriendQuestsWS` | competitive_and_events | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UpdateProfileWS` | profiles_and_leaderboards | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `UpdateRecapWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UpdateUserStorageWS` | profiles_and_leaderboards | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UpgradeCustomTalentWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UpgradeItemWS` | economy_and_payments | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `UseAuthCodeWS` | auth_and_account | `main` | `Sensitive` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Sensitive RPC; gated behind allow_unsafe_controllers |
| `UsePasswordResetHashWS` | auth_and_account | `main` | `Sensitive` | `expression` | `ApiEvent` | `BLOCKED` | P2 | Sensitive RPC; gated behind allow_unsafe_controllers |
| `User2faWS` | auth_and_account | `main` | `Sensitive` | `object` | `ApiEvent` | `IMPLEMENTED` | P0 | Wrapped in SDK (static-only protocol status; mock-verified) |
| `VerifyGameStateWS` | profiles_and_leaderboards | `main` | `Sensitive` | `object` | `ApiEvent` | `SCHEMA_KNOWN` | P2 | Sensitive RPC (gated behind allow_unsafe_controllers); static schema known |
| `VerifyGmWS` | general | `main` | `Administrative` | `null` | `ApiEvent` | `BLOCKED` | P2 | Excluded by safety policy (Administrative) |
| `ViewChannelWS` | chat | `chat` | `StateChanging` | `object` | `SkipEvent\|None` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
| `VoteGuideWS` | general | `main` | `StateChanging` | `object` | `ApiEvent` | `BLOCKED` | P2 | Mutating RPC; gated behind allow_state_changing |
