#!/usr/bin/env python3
"""Generate Phase 4 (M34) offline Write API Assessment & Architecture Spec.

Deterministic and strictly offline: reads only local repository artifacts under
``protocol/``, ``evidence/``, and ``assets/index-1064.js``. Makes no network
calls and never reads user session files.

Outputs:
- ``discovery/WRITE_API_ASSESSMENT.json``
- ``docs/WRITE_API_ASSESSMENT.md``
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from minesweeper_sdk.models import SafetyClass  # noqa: E402

BASELINE_BUILD = 1089
STATIC_BUNDLE = "assets/index-1064.js"

# Legacy Safety Policy v1 rules (preserved solely to record the 16 -> 0 Unknown diff).
_ADMIN_PREFIXES = ("Admin", "RoyaleAdmin", "VerifyGm", "Ban")
_SENSITIVE_SUBSTRINGS = (
    "Password",
    "2fa",
    "AuthCode",
    "Withdrawal",
    "Invoice",
    "Payment",
    "Transfer",
    "DeleteAccount",
    "TerminateSession",
    "Email",
    "SocialAccount",
    "SignIn",
    "Register",
    "LogOut",
    "Logout",
)
_STATE_CHANGING_PREFIXES = (
    "Start",
    "Click",
    "Buy",
    "Sell",
    "Save",
    "Cancel",
    "Collect",
    "Boost",
    "Disassemble",
    "Upgrade",
    "Disenchant",
    "Generate",
    "Reset",
    "Burn",
    "Send",
    "Remove",
    "Mark",
    "Report",
    "Create",
    "Join",
    "Leave",
    "Quit",
    "Spin",
    "Use",
    "Vote",
    "Toggle",
    "Refresh",
    "Replace",
    "Set",
    "Update",
    "Participate",
    "Block",
    "Unblock",
    "Equip",
    "Unequip",
    "Exchange",
    "Claim",
    "Accept",
    "Decline",
    "Reject",
    "GameCommand",
    "RequestHint",
    "Track",
    "Actualise",
    "View",
    "Observe",
    "Pay",
    "Enter",
    "Finish",
    "Retry",
    "Open",
    "Close",
    "Unlink",
    "Link",
    "Watch",
    "Unwatch",
)
_SESSION_SCOPED_EXACT = frozenset(
    {
        "CheckActiveArenaWS",
        "GetActiveDuelWS",
        "GetPvpDataWS",
        "GetContactsWS",
        "GetQuestsWS",
        "GetEquipmentDataWS",
        "GetWheelDataWS",
        "GetArenaDataWS",
        "GetTalentsDataWS",
        "LoadMoreWS",
        "CheckExchangesExistWS",
        "CheckSuccessExchangesWS",
        "CheckSuccessTradesWS",
        "CheckEventCompensationWS",
        "CheckPvpSeasonRewardWS",
        "CheckSpecialOffersWS",
        "CheckArenaFinishedWS",
        "GetGlobalQuestPositionsWS",
        "GetSendFriendQuestDataWS",
    }
)
_PUBLIC_READ_PREFIXES = ("Get", "Fetch", "Search", "Check")

# Target M34 reclassified SafetyClass mapping for all 16 former Unknown controllers.
M34_UNKNOWN_RECLASSIFICATIONS: dict[str, tuple[SafetyClass, str]] = {
    "ConfirmExchangeWS": (
        SafetyClass.STATE_CHANGING,
        "Finalizes a P2P coin/item exchange; prefix 'Confirm' was missing from v1 heuristics.",
    ),
    "MakeVipPurchaseWS": (
        SafetyClass.STATE_CHANGING,
        "Executes a VIP shop purchase spending currency/coins; prefix 'Make' was missing from v1 heuristics.",
    ),
    "ChangeShopGemWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates a shop slot gem configuration; prefix 'Change' was missing from v1 heuristics.",
    ),
    "ChangeShopPropertyWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates a shop slot property configuration; prefix 'Change' was missing from v1 heuristics.",
    ),
    "ChangeEventShopGemWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates an event shop slot gem configuration; prefix 'Change' was missing from v1 heuristics.",
    ),
    "ChangeEventShopPropertyWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates an event shop slot property configuration; prefix 'Change' was missing from v1 heuristics.",
    ),
    "ChangeSpecialOfferProductWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates selected product within a special offer; prefix 'Change' was missing from v1 heuristics.",
    ),
    "ChangeLobbyWS": (
        SafetyClass.STATE_CHANGING,
        "Mutates championship lobby slot assignment; prefix 'Change' was missing from v1 heuristics.",
    ),
    "DeleteFriendQuestWS": (
        SafetyClass.STATE_CHANGING,
        "Deletes a friend quest; prefix 'Delete' (non-account) was missing from v1 heuristics.",
    ),
    "DowngradeQuestWS": (
        SafetyClass.STATE_CHANGING,
        "Downgrades an active quest tier; prefix 'Downgrade' was missing from v1 heuristics.",
    ),
    "NewGameWS": (
        SafetyClass.STATE_CHANGING,
        "role=game fire-and-forget command that starts a new game session.",
    ),
    "GameClickWS": (
        SafetyClass.STATE_CHANGING,
        "role=game fire-and-forget command that submits board click actions.",
    ),
    "AnalyseBoardWS": (
        SafetyClass.PUBLIC_READ_ONLY,
        "role=hint read-only board analyzer; returns {gameId, hint, lastClick} without mutating board state.",
    ),
    "SyncLobbyStateWS": (
        SafetyClass.PUBLIC_READ_ONLY,
        "skipRateLimit=True lobby state poll returning {lobby, player1InGame, player2InGame}.",
    ),
    "InitBillingWS": (
        SafetyClass.SESSION_SCOPED,
        "Session-scoped billing dialog bootstrap returning rates, user balances, bonuses, and special offers.",
    ),
    "InitChatWS": (
        SafetyClass.SESSION_SCOPED,
        "role=chat fire-and-forget bootstrap; server responds with InitChatEvent for the active session.",
    ),
}

# Canonical M34 tier sets — kept 100% identical to minesweeper_sdk.write_policy.
SIDE_EFFECT_CAUTION_CONTROLLERS: frozenset[str] = frozenset(
    {
        "CheckArenaFinishedWS",
        "CheckEventCompensationWS",
        "CheckPvpSeasonRewardWS",
        "CheckSeasonRewardWS",
        "CheckChampRewardWS",
    }
)

LOW_RISK_STATE_CONTROLLERS: frozenset[str] = frozenset(
    {
        "SetChannelFavoriteWS",
        "SetFriendFavoriteWS",
        "SetExchangesAsViewedWS",
        "ViewChannelWS",
        "MarkMessageWS",
        "UpdateAllowFriendQuestsWS",
        "UpdateUserStorageWS",
        "UpdateRecapWS",
        "ToggleHintWS",
        "ToggleStoreLockWS",
        "TrackPromoWS",
        "TrackViewWS",
        "ActualiseQueueWS",
        "JoinQueueWS",
        "LeaveQueueWS",
        "StartWatchWS",
        "CancelWatchWS",
        "ObserveDuelWS",
        "VoteGuideWS",
    }
)

GAMEPLAY_AND_PROGRESSION_CONTROLLERS: frozenset[str] = frozenset(
    {
        "NewGameWS",
        "GameClickWS",
        "JoinGameWS",
        "LeaveGameWS",
        "EnterGameWS",
        "ReportFailWS",
        "RequestHintWS",
        "StartArenaWS",
        "FinishArenaWS",
        "CollectQuestWS",
        "CollectSentFriendQuestWS",
        "CollectDailyLoginRewardWS",
        "ReplaceQuestWS",
        "ReplaceClubQuestWS",
        "DowngradeQuestWS",
        "DeleteFriendQuestWS",
        "SendFriendQuestWS",
        "ParticipateInGlobalQuestWS",
        "CreateLobbyWS",
        "ChangeLobbyWS",
        "QuitDuelWS",
        "EquipItemWS",
        "UnequipItemWS",
        "SaveTalentsWS",
        "SaveCustomTalentsWS",
        "SaveNftWS",
        "StartHauntedFortuneWS",
        "LeaveHauntedGameWS",
        "CreateChannelWS",
        "CloseChannelWS",
        "RemoveMessageWS",
        "BlockUserWS",
        "UnblockUserWS",
        "ReportChatAbuseWS",
        "ReportUserAbuseWS",
        "SendMessageWS",
    }
)

HIGH_RISK_FINANCIAL_CONTROLLERS: frozenset[str] = frozenset(
    {
        "BuyTradeWS",
        "SaveTradeWS",
        "CancelTradeWS",
        "CollectTradeWS",
        "SaveExchangeWS",
        "CancelExchangeWS",
        "ConfirmExchangeWS",
        "MakeVipPurchaseWS",
        "PayWithWalletWS",
        "BurnItemWS",
        "DisassembleItemWS",
        "DisenchantCustomTalentWS",
        "BoostItemWS",
        "UpgradeItemWS",
        "UpgradeCustomTalentWS",
        "BuyEssenceWS",
        "BuyEventShopSlotWS",
        "BuyGameHintWS",
        "BuyStoreSlotWS",
        "BuyTalentCoinsWS",
        "BuyTalentSlotWS",
        "ExchangeTalentCoinWS",
        "GenerateCustomTalentWS",
        "GenerateTokenWS",
        "RefreshStoreSlotsWS",
        "ResetTalentsWS",
        "SpinWheelWS",
        "ChangeShopGemWS",
        "ChangeShopPropertyWS",
        "ChangeEventShopGemWS",
        "ChangeEventShopPropertyWS",
        "ChangeSpecialOfferProductWS",
    }
)

SENSITIVE_ACCOUNT_CONTROLLERS: frozenset[str] = frozenset(
    {
        "SignInWS",
        "User2faWS",
        "UpdateProfileWS",
        "GetAuthCodeWS",
        "UseAuthCodeWS",
        "GetSocialAccountsWS",
        "UnlinkSocialAccountWS",
        "TerminateSessionWS",
        "SendPasswordResetEmailWS",
        "CheckPasswordResetHashWS",
        "UsePasswordResetHashWS",
        "CreateInvoiceWS",
        "CheckPaidInvoiceWS",
        "GetInvoicesWS",
        "GetInvoiceDetailDataWS",
        "CreateWithdrawalWS",
        "CancelWithdrawalWS",
        "GetWithdrawalDetailDataWS",
        "VerifyGameStateWS",
    }
)

PERMANENTLY_FORBIDDEN_CONTROLLERS: frozenset[str] = frozenset(
    {
        "DeleteAccountWS",
    }
)

# Reversibility and retry-safety sets — kept 100% identical to minesweeper_sdk.write_policy.
_REVERSIBLE_LOW_RISK_RETRY_SAFE: frozenset[str] = frozenset(
    {
        "SetChannelFavoriteWS",
        "SetFriendFavoriteWS",
        "SetExchangesAsViewedWS",
        "ViewChannelWS",
        "MarkMessageWS",
        "UpdateAllowFriendQuestsWS",
        "UpdateUserStorageWS",
        "UpdateRecapWS",
        "VoteGuideWS",
    }
)

_REVERSIBLE_CONTROLLERS: frozenset[str] = frozenset(
    LOW_RISK_STATE_CONTROLLERS
    | {
        "EquipItemWS",
        "UnequipItemWS",
        "SaveTalentsWS",
        "SaveCustomTalentsWS",
        "SaveNftWS",
        "BlockUserWS",
        "UnblockUserWS",
        "ChangeShopGemWS",
        "ChangeShopPropertyWS",
        "ChangeEventShopGemWS",
        "ChangeEventShopPropertyWS",
        "ChangeSpecialOfferProductWS",
    }
)

_PARTIALLY_REVERSIBLE_CONTROLLERS: frozenset[str] = frozenset(
    {
        "NewGameWS",
        "GameClickWS",
        "JoinGameWS",
        "EnterGameWS",
        "StartArenaWS",
        "CreateLobbyWS",
        "ChangeLobbyWS",
        "CreateChannelWS",
        "SaveTradeWS",
        "CancelTradeWS",
        "SaveExchangeWS",
        "CancelExchangeWS",
        "CancelWithdrawalWS",
        "UpdateProfileWS",
    }
)

_IRREVERSIBLE_CONTROLLERS: frozenset[str] = frozenset(
    {
        "DeleteAccountWS",
        "FinishArenaWS",
        "CollectQuestWS",
        "CollectSentFriendQuestWS",
        "CollectDailyLoginRewardWS",
        "ReplaceQuestWS",
        "ReplaceClubQuestWS",
        "DowngradeQuestWS",
        "DeleteFriendQuestWS",
        "SendFriendQuestWS",
        "ParticipateInGlobalQuestWS",
        "QuitDuelWS",
        "ReportFailWS",
        "RequestHintWS",
        "CloseChannelWS",
        "RemoveMessageWS",
        "ReportChatAbuseWS",
        "ReportUserAbuseWS",
        "SendMessageWS",
        "StartHauntedFortuneWS",
        "LeaveHauntedGameWS",
        "LeaveGameWS",
        "BuyTradeWS",
        "CollectTradeWS",
        "ConfirmExchangeWS",
        "MakeVipPurchaseWS",
        "PayWithWalletWS",
        "BurnItemWS",
        "DisassembleItemWS",
        "DisenchantCustomTalentWS",
        "BoostItemWS",
        "UpgradeItemWS",
        "UpgradeCustomTalentWS",
        "BuyEssenceWS",
        "BuyEventShopSlotWS",
        "BuyGameHintWS",
        "BuyStoreSlotWS",
        "BuyTalentCoinsWS",
        "BuyTalentSlotWS",
        "ExchangeTalentCoinWS",
        "GenerateCustomTalentWS",
        "GenerateTokenWS",
        "RefreshStoreSlotsWS",
        "ResetTalentsWS",
        "SpinWheelWS",
        "TerminateSessionWS",
        "UnlinkSocialAccountWS",
        "SendPasswordResetEmailWS",
        "UsePasswordResetHashWS",
        "UseAuthCodeWS",
        "CreateWithdrawalWS",
        "CreateInvoiceWS",
    }
)

TRADING_CONTROLLERS: tuple[str, ...] = (
    "BuyTradeWS",
    "SaveTradeWS",
    "CancelTradeWS",
    "CollectTradeWS",
    "SaveExchangeWS",
    "CancelExchangeWS",
    "ConfirmExchangeWS",
)

TRADING_NOTES: dict[str, dict[str, str]] = {
    "BuyTradeWS": {
        "static_callsite": "assets/index-1064.js@275813 (bestOffer=!0 auto-buy) and @283720 (direct buy)",
        "observed_response": "{isSuccess, bestOfferError?}",
        "semantics": "Executes a market purchase against an active trade listing (or best-offer match).",
        "idempotency_note": "Not retry-safe. expectedPrice protects against price slippage, not duplicate purchases of remaining quantity.",
        "reversibility_note": "Irreversible once settled; coins and items transfer immediately to the counterparty.",
    },
    "SaveTradeWS": {
        "static_callsite": "assets/index-1064.js@261693 (SellingDialog)",
        "observed_response": "{newTrade, delay}",
        "semantics": "Creates or updates a listing inside SellingDialog. Still static-only; fee rules, limits, and full create-vs-update semantics are not runtime-verified.",
        "idempotency_note": "Not retry-safe. No client idempotency key; repeated submission may create duplicate listings or modify active quantity.",
        "reversibility_note": "Partially reversible via CancelTradeWS only while unfilled; matched units cannot be undone.",
    },
    "CancelTradeWS": {
        "static_callsite": "assets/index-1064.js@261912 (SellingDialog) and @293323 (market list)",
        "observed_response": "callback ignored in client",
        "semantics": "Cancels an active trade listing identified by tradeId.",
        "idempotency_note": "Not retry-safe. Server behavior on duplicate cancel or fill-vs-cancel race is unverified.",
        "reversibility_note": "Partially reversible in policy metadata (relisting requires a new SaveTradeWS, without guaranteed queue position or fill equivalence).",
    },
    "CollectTradeWS": {
        "static_callsite": "assets/index-1064.js@293252 (#collect_btn_{tradeId})",
        "observed_response": "callback ignored in client (triggers refresh)",
        "semantics": "Collects/settles proceeds or items from a completed trade.",
        "idempotency_note": "Not retry-safe. No runtime contract against duplicate settlement calls.",
        "reversibility_note": "Irreversible settlement action.",
    },
    "SaveExchangeWS": {
        "static_callsite": "assets/index-1064.js@860276 (#exchange_save_btn)",
        "observed_response": "{exchangeId}",
        "semantics": "Creates or updates a direct P2P exchange offer specifying seller/buyer coins and items.",
        "idempotency_note": "Not retry-safe. Submitting with empty/new exchangeId may create duplicate P2P exchange offers.",
        "reversibility_note": "Partially reversible via CancelExchangeWS before counterparty confirmation.",
    },
    "CancelExchangeWS": {
        "static_callsite": "assets/index-1064.js@268348 and @858678 (exchange_sure_cancel dialog)",
        "observed_response": "{exchangeId} at @858678",
        "semantics": "Cancels a pending P2P exchange offer.",
        "idempotency_note": "Not retry-safe. Cancel-vs-confirm race behavior is unverified.",
        "reversibility_note": "Partially reversible in policy metadata (a new offer must be recreated via SaveExchangeWS; counterparty approval resets).",
    },
    "ConfirmExchangeWS": {
        "static_callsite": "assets/index-1064.js@859188 (exchange_sure_confirm dialog)",
        "observed_response": "{exchangeWasChanged, isQuestListFull, exchangeId}",
        "semantics": "Former Unknown controller (prefix 'Confirm' absent from v1 heuristics); now explicitly StateChanging / high_risk_financial. Finalizes a P2P exchange using an optimistic-concurrency exchangeData snapshot.",
        "idempotency_note": "Not retry-safe. Server returns exchangeWasChanged if mutated concurrently, but no client idempotency key exists.",
        "reversibility_note": "Irreversible once confirmed; coins and items transfer immediately between seller and buyer.",
    },
}

TRADING_PRECONDITIONS: tuple[str, ...] = (
    "Runtime-verified request/response semantics in a controlled, authorized environment (including direction, fees, limits, and full error payloads).",
    "Explicit user confirmation token plus a mandatory dry_run / confirm two-step workflow.",
    "Safety Policy v2 gating: allow_financial_writes=True AND explicit per-controller membership in WritePolicyConfig.allowed_controllers (disabled by default).",
    "Duplicate-submit protection: protocol idempotency key if supported, otherwise a local dedupe lock with a recent-submit cache (never auto-retry).",
    "Structured, redacted audit logging via WritePolicyConfig.audit_hook (request summary, response status, timestamp, non-secret session fingerprint).",
    "Explicit error taxonomy covering validation, auth, RPC failure, timeout, rate limit, insufficient balance, slippage, and concurrent modification.",
    "Rollback and compensation awareness: do not assume automatic reversibility; handle partial fills, stale exchangeData snapshots, and non-atomic failures explicitly.",
)

SIDE_EFFECT_CAUTION_DETAILS: dict[str, dict[str, str]] = {
    "CheckArenaFinishedWS": {
        "reason": "Called alongside FinishArenaWS when gameNumber >= r.games; may trigger arena completion state or UI settlement.",
        "static_evidence": "assets/index-1064.js@529700 (skipRateLimit=True, limitedFunctionality=True)",
        "policy": "Do not auto-invoke during live read-only sweeps; requires explicit caution review before enabling.",
    },
    "CheckEventCompensationWS": {
        "reason": "Callback receives {comp} and opens EventCompensationDialog; server may mark compensation checked/issued.",
        "static_evidence": "assets/index-1064.js@488796 (EventCompensationDialog)",
        "policy": "Do not auto-invoke during live read-only sweeps; treat as side_effect_caution.",
    },
    "CheckPvpSeasonRewardWS": {
        "reason": "Callback receives {pvpSeasonReward, operation} and opens PvpSeasonRewardDialog; may finalize reward issuance.",
        "static_evidence": "assets/index-1064.js@510232 (PvpSeasonRewardDialog, skipRateLimit=True)",
        "policy": "Do not auto-invoke during live read-only sweeps; treat as side_effect_caution.",
    },
    "CheckSeasonRewardWS": {
        "reason": "Callback receives {operation} and opens SeasonRewardDialog; may mark or issue season reward state.",
        "static_evidence": "assets/index-1064.js@913564 (SeasonRewardDialog, skipRateLimit=True)",
        "policy": "Do not auto-invoke during live read-only sweeps; treat as side_effect_caution.",
    },
    "CheckChampRewardWS": {
        "reason": "Callback receives {reward} and opens ChampRewardDialog; may alter unclaimed championship reward state.",
        "static_evidence": "assets/index-1064.js@803440 (ChampRewardDialog)",
        "policy": "Do not auto-invoke during live read-only sweeps; treat as side_effect_caution.",
    },
}

CAUTION_FLAG_READS: list[dict[str, Any]] = [
    {
        "controller": "GetTradeDetailDataWS",
        "sdk_parameter": "visit",
        "protocol_field": "tradeDetailVisit",
        "safe_default": False,
        "caution_value": True,
        "static_evidence": "assets/index-1064.js@276909 (tradeDetailVisit:!0 on detail view) vs @279779 (tradeDetailVisit:!1 on buy dialog)",
        "reason": "Setting tradeDetailVisit=True may increment backend view counters or mark the listing as visited; default to False for read-only inspection.",
        "policy": "Keep default visit=False in read-only SDK wrappers.",
    },
    {
        "controller": "GetNftWS",
        "sdk_parameter": "isUpdate",
        "protocol_field": "isUpdate",
        "safe_default": False,
        "caution_value": True,
        "static_evidence": "assets/index-1064.js@1090475 (r70(!1) default; r20 updates tokens when isUpdate is truthy)",
        "reason": "Setting isUpdate=True triggers token refresh/update handling and may mutate backend cached NFT token state.",
        "policy": "Keep default isUpdate=False in read-only SDK wrappers.",
    },
]

TIER_ORDER: tuple[str, ...] = (
    "high_risk_financial",
    "gameplay_and_progression",
    "low_risk_state",
    "sensitive_account",
    "permanently_forbidden",
)

TIER_POLICY_META: dict[str, dict[str, Any]] = {
    "high_risk_financial": {
        "recommended_sdk_status": "unexposed_gated_allowlist_only",
        "required_gates": [
            "WritePolicyConfig.allow_financial_writes=True",
            "WritePolicyConfig.allowed_controllers explicit controller name",
            "no_auto_retry",
            "dry_run_and_confirm_recommended",
            "audit_hook_recommended",
        ],
        "summary": "Marketplace trades, P2P exchanges, wallet/VIP purchases, item destruction/crafting, shop slot mutations, and randomized spending (SpinWheelWS). Disabled by default and never enabled by tier flag alone.",
    },
    "gameplay_and_progression": {
        "recommended_sdk_status": "unexposed_opt_in_tier",
        "required_gates": [
            "WritePolicyConfig.allow_gameplay_and_progression=True",
            "no_auto_retry",
            "audit_hook_recommended",
        ],
        "summary": "Active gameplay inputs, arena/duel/lobby mutations, quests, equipment/talents/NFT loadouts, haunted event actions, and chat/social moderation actions (including SendMessageWS, which remains SafetyClass.Sensitive).",
    },
    "low_risk_state": {
        "recommended_sdk_status": "unexposed_opt_in_tier",
        "required_gates": [
            "WritePolicyConfig.allow_low_risk_state=True",
            "audit_hook_recommended",
        ],
        "summary": "Favorites, read/viewed markers, UI preferences, storage/recap updates, promo/view telemetry, queue/watch toggles, and guide voting. Only the 9 idempotent preference/marker controllers are marked retry_safe=True.",
    },
    "sensitive_account": {
        "recommended_sdk_status": "restricted_auth_and_billing_boundary",
        "required_gates": [
            "explicit_security_boundary",
            "no_auto_retry",
            "secret_redaction",
            "never_expose_as_default_write_tool",
        ],
        "summary": "Authentication, 2FA, profile updates, auth codes, social account linking, session termination, password resets, invoices, withdrawals, and anti-cheat state verification. (Note: SignInWS and User2faWS exist solely on the dedicated auth path.)",
    },
    "permanently_forbidden": {
        "recommended_sdk_status": "permanently_blocked",
        "required_gates": [
            "hard_denied_in_write_policy",
            "not_overridable_by_allow_unsafe",
            "not_overridable_by_allowed_controllers",
        ],
        "summary": "All 48 Administrative/moderation controllers plus DeleteAccountWS (49 total). Hard-denied unconditionally under Safety Policy v2.",
    },
}


def _classify_v1(raw: dict[str, Any]) -> SafetyClass:
    """Classify a controller using legacy Safety Policy v1 rules."""
    name = raw["controller"]
    category = raw.get("category", "general")
    flags = raw.get("flags", {})
    comm_class = raw.get("communication_class", "unknown")
    req_kind = raw.get("request_schema", {}).get("kind", "unknown")

    if category == "moderation_and_admin" or name.startswith(_ADMIN_PREFIXES):
        return SafetyClass.ADMINISTRATIVE
    if flags.get("sensitiveRequest") or flags.get("closesSession") or any(s in name for s in _SENSITIVE_SUBSTRINGS):
        return SafetyClass.SENSITIVE
    if comm_class == "unknown" or req_kind == "unknown":
        return SafetyClass.UNKNOWN
    if name.startswith(_STATE_CHANGING_PREFIXES):
        return SafetyClass.STATE_CHANGING
    if name in _SESSION_SCOPED_EXACT:
        return SafetyClass.SESSION_SCOPED
    if name.startswith(_PUBLIC_READ_PREFIXES):
        return SafetyClass.PUBLIC_READ_ONLY
    return SafetyClass.UNKNOWN


def _classify_v2(raw: dict[str, Any]) -> tuple[SafetyClass, SafetyClass]:
    """Return (previous_v1_class, new_v2_class) for a controller."""
    prev = _classify_v1(raw)
    name = raw["controller"]
    if name in M34_UNKNOWN_RECLASSIFICATIONS:
        return prev, M34_UNKNOWN_RECLASSIFICATIONS[name][0]
    return prev, prev


def _classify_risk_tier(controller: str, safety_class: SafetyClass) -> str:
    """Return the granular M34 risk tier name (fail-closed)."""
    if safety_class == SafetyClass.ADMINISTRATIVE or controller in PERMANENTLY_FORBIDDEN_CONTROLLERS:
        return "permanently_forbidden"
    if controller in HIGH_RISK_FINANCIAL_CONTROLLERS:
        return "high_risk_financial"
    if controller in GAMEPLAY_AND_PROGRESSION_CONTROLLERS:
        return "gameplay_and_progression"
    if controller in LOW_RISK_STATE_CONTROLLERS:
        return "low_risk_state"
    if controller in SENSITIVE_ACCOUNT_CONTROLLERS:
        return "sensitive_account"
    if controller in SIDE_EFFECT_CAUTION_CONTROLLERS:
        return "side_effect_caution"
    if safety_class in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED):
        return "read_only"
    if safety_class == SafetyClass.SENSITIVE:
        return "sensitive_account"
    return "high_risk_financial"


def _get_reversibility(controller: str, risk_tier: str) -> str:
    if controller in _IRREVERSIBLE_CONTROLLERS:
        return "irreversible"
    if controller in _PARTIALLY_REVERSIBLE_CONTROLLERS:
        return "partially_reversible"
    if controller in _REVERSIBLE_CONTROLLERS:
        return "reversible"
    if risk_tier == "read_only":
        return "read_only"
    return "unknown"


def _is_retry_safe(controller: str, risk_tier: str) -> bool:
    if risk_tier == "read_only":
        return True
    if risk_tier == "low_risk_state":
        return controller in _REVERSIBLE_LOW_RISK_RETRY_SAFE
    return False


def _load_controllers(root: Path) -> list[dict[str, Any]]:
    ctrl_dir = root / "protocol" / "controllers"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ctrl_dir.glob("*.json"))]


def build_assessment(root: Path = ROOT) -> dict[str, Any]:
    """Build the complete deterministic M34 write-API assessment dictionary."""
    raw_controllers = _load_controllers(root)
    if len(raw_controllers) != 254:
        raise ValueError(f"Expected 254 controllers in protocol/controllers, found {len(raw_controllers)}")

    v1_counts: Counter[str] = Counter()
    v2_counts: Counter[str] = Counter()
    tier_counts: Counter[str] = Counter()
    reversibility_counts: Counter[str] = Counter()
    non_read_entries: list[dict[str, Any]] = []
    side_effect_caution_reads: list[dict[str, Any]] = []
    reclassified_entries: list[dict[str, Any]] = []

    by_name: dict[str, dict[str, Any]] = {}
    for raw in raw_controllers:
        name = raw["controller"]
        prev_sc, new_sc = _classify_v2(raw)
        v1_counts[prev_sc.value] += 1
        v2_counts[new_sc.value] += 1

        req = raw.get("request_schema", {})
        resp = raw.get("response_schema", {})
        flags = raw.get("flags", {})
        rt = raw.get("runtime_verification", {})
        tier = _classify_risk_tier(name, new_sc)
        reversibility = _get_reversibility(name, tier)
        retry_safe = _is_retry_safe(name, tier)

        if name in M34_UNKNOWN_RECLASSIFICATIONS:
            _, rationale = M34_UNKNOWN_RECLASSIFICATIONS[name]
            reclassified_entries.append(
                {
                    "controller": name,
                    "previous_safety_class": prev_sc.value,
                    "new_safety_class": new_sc.value,
                    "risk_tier": tier,
                    "role": raw["role"],
                    "category": raw.get("category", "general"),
                    "communication_class": raw.get("communication_class", "unknown"),
                    "request_kind": req.get("kind", "unknown"),
                    "request_fields": sorted(req.get("fields", {}).keys()),
                    "rationale": rationale,
                }
            )

        if name in SIDE_EFFECT_CAUTION_CONTROLLERS:
            detail = SIDE_EFFECT_CAUTION_DETAILS[name]
            side_effect_caution_reads.append(
                {
                    "controller": name,
                    "role": raw["role"],
                    "category": raw.get("category", "general"),
                    "safety_class": new_sc.value,
                    "risk_tier": tier,
                    "communication_class": raw.get("communication_class", "unknown"),
                    "mapping_completeness": raw.get("mapping_completeness", "partial"),
                    "runtime_status": rt.get("status", "static-only"),
                    "request_kind": req.get("kind", "unknown"),
                    "request_fields": sorted(req.get("fields", {}).keys()),
                    "flags": dict(flags),
                    "static_evidence": detail["static_evidence"],
                    "reason": detail["reason"],
                    "policy": detail["policy"],
                }
            )

        if new_sc in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED):
            continue

        tier_counts[tier] += 1
        reversibility_counts[reversibility] += 1
        meta = TIER_POLICY_META[tier]
        required_gates = list(meta["required_gates"])
        if tier == "high_risk_financial" and name in TRADING_CONTROLLERS:
            required_gates.append("trading_preconditions_7_gates")
        if name == "SendMessageWS":
            required_gates.append("sensitive_class_review")

        entry: dict[str, Any] = {
            "controller": name,
            "role": raw["role"],
            "category": raw.get("category", "general"),
            "safety_class": new_sc.value,
            "previous_safety_class": prev_sc.value,
            "communication_class": raw.get("communication_class", "unknown"),
            "mapping_completeness": raw.get("mapping_completeness", "partial"),
            "runtime_status": rt.get("status", "static-only"),
            "source_location": raw.get("source_location", ""),
            "request_kind": req.get("kind", "unknown"),
            "request_fields": sorted(req.get("fields", {}).keys()),
            "associated_event": resp.get("associated_event", "ApiEvent"),
            "flags": dict(flags),
            "risk_tier": tier,
            "reversibility": reversibility,
            "retry_safe": retry_safe,
            "recommended_sdk_status": meta["recommended_sdk_status"],
            "required_gates": required_gates,
        }
        non_read_entries.append(entry)
        by_name[name] = entry

    trading_assessment: list[dict[str, Any]] = []
    for name in TRADING_CONTROLLERS:
        entry = by_name[name]
        note = TRADING_NOTES[name]
        trading_assessment.append(
            {
                "controller": name,
                "safety_class": entry["safety_class"],
                "previous_safety_class": entry["previous_safety_class"],
                "risk_tier": entry["risk_tier"],
                "runtime_status": entry["runtime_status"],
                "request_fields": entry["request_fields"],
                "reversibility": entry["reversibility"],
                "retry_safe": entry["retry_safe"],
                "static_callsite": note["static_callsite"],
                "observed_response": note["observed_response"],
                "semantics": note["semantics"],
                "idempotency_note": note["idempotency_note"],
                "reversibility_note": note["reversibility_note"],
            }
        )

    # Sanity checks enforcing exact M34 invariants.
    expected_v2 = {
        "PublicReadOnly": 78,
        "SessionScoped": 21,
        "StateChanging": 86,
        "Sensitive": 21,
        "Administrative": 48,
    }
    if dict(v2_counts) != expected_v2:
        raise AssertionError(f"Unexpected v2 safety class counts: {dict(v2_counts)} != {expected_v2}")
    if len(non_read_entries) != 155:
        raise AssertionError(f"Expected 155 non-read controllers, got {len(non_read_entries)}")
    if len(reclassified_entries) != 16:
        raise AssertionError(f"Expected 16 reclassified controllers, got {len(reclassified_entries)}")
    if len(side_effect_caution_reads) != 5:
        raise AssertionError(f"Expected 5 side_effect_caution reads, got {len(side_effect_caution_reads)}")
    if tier_counts["permanently_forbidden"] != 49:
        raise AssertionError(f"Expected 49 permanently_forbidden, got {tier_counts['permanently_forbidden']}")

    return {
        "milestone": "M34",
        "baseline_build": BASELINE_BUILD,
        "static_bundle": STATIC_BUNDLE,
        "policy_decision": {
            "mutating_domain_wrappers_exposed_by_default": False,
            "mode": "opt_in_per_controller_via_write_policy_config",
            "policy_version": "Safety Policy v2",
            "high_risk_financial_requires_explicit_allowlist": True,
            "permanently_forbidden_overridable": False,
            "summary": (
                "All mutating domain wrappers remain unexposed by default. "
                "Write execution is opt-in only via WritePolicyConfig (Safety Policy v2); "
                "high_risk_financial controllers additionally require explicit per-controller "
                "allowlisting, and permanently_forbidden controllers (48 Administrative + "
                "DeleteAccountWS) are hard-denied unconditionally."
            ),
        },
        "summary": {
            "total_controllers": len(raw_controllers),
            "safe_read_and_session": v2_counts["PublicReadOnly"] + v2_counts["SessionScoped"],
            "non_read_controllers": len(non_read_entries),
            "unknown_before": v1_counts["Unknown"],
            "unknown_after": v2_counts["Unknown"],
            "reclassified_count": len(reclassified_entries),
            "side_effect_caution_reads_count": len(side_effect_caution_reads),
            "caution_flag_reads_count": len(CAUTION_FLAG_READS),
            "by_safety_class_v1": {k: v1_counts[k] for k in sorted(v1_counts)},
            "by_safety_class": {
                "PublicReadOnly": v2_counts["PublicReadOnly"],
                "SessionScoped": v2_counts["SessionScoped"],
                "StateChanging": v2_counts["StateChanging"],
                "Sensitive": v2_counts["Sensitive"],
                "Administrative": v2_counts["Administrative"],
                "Unknown": 0,
            },
            "by_risk_tier": {t: tier_counts[t] for t in TIER_ORDER},
            "by_reversibility": {k: reversibility_counts[k] for k in sorted(reversibility_counts)},
            "retry_safe_non_read_count": sum(1 for e in non_read_entries if e["retry_safe"]),
        },
        "reclassified_former_unknown": sorted(reclassified_entries, key=lambda item: item["controller"]),
        "marketplace_and_trading_assessment": {
            "controllers": trading_assessment,
            "sell_api_research_gaps_addressed": [
                "Documented static-only SellingDialog callsite for SaveTradeWS ({newTrade, delay}) while keeping sell direction/fees/limits marked not runtime-verified.",
                "Updated GetNewTradeDataWS and GetBestOfferTradeWS runtime status note (now runtime-response-verified in protocol/).",
                "Eliminated Unknown blind spot on ConfirmExchangeWS (now explicitly StateChanging / high_risk_financial).",
                "Explicitly recorded reversibility and non-retry-safe idempotency posture for all 7 trading/exchange controllers.",
                "Codified 7 mandatory preconditions before any future mutating marketplace wrapper is implemented.",
            ],
            "mandatory_preconditions": list(TRADING_PRECONDITIONS),
        },
        "tier_policies": {t: TIER_POLICY_META[t] for t in TIER_ORDER},
        "side_effect_caution_reads": sorted(side_effect_caution_reads, key=lambda item: item["controller"]),
        "caution_flag_reads": list(CAUTION_FLAG_READS),
        "controllers": sorted(non_read_entries, key=lambda item: item["controller"]),
    }


def _fmt_fields(fields: list[str]) -> str:
    return ", ".join(f"`{f}`" for f in fields) if fields else "*(none / null)*"


def render_markdown(data: dict[str, Any]) -> str:
    """Render docs/WRITE_API_ASSESSMENT.md deterministically from assessment data."""
    summary = data["summary"]
    by_v1 = summary["by_safety_class_v1"]
    by_v2 = summary["by_safety_class"]
    by_tier = summary["by_risk_tier"]
    by_ctrl = {item["controller"]: item for item in data["controllers"]}

    lines: list[str] = [
        "# Write API Assessment & Safety Policy v2 Architecture Spec (M34)",
        "",
        "> **Status:** Complete (offline static/protocol audit, build `1089` catalog + `assets/index-1064.js`).",
        "> **No live write calls were executed.** Machine-readable artifact: [WRITE_API_ASSESSMENT.json](../discovery/WRITE_API_ASSESSMENT.json).",
        "> Generated deterministically by [audit_write_apis.py](../scripts/audit_write_apis.py).",
        "",
        "## 1. Executive Summary & 254-Controller Safety Posture",
        "",
        "Phase 4 (M34) eliminates all `Unknown` safety classifications across the canonical `254`-controller protocol catalog, assigns every non-read controller to a granular `WriteRiskTier`, and documents Safety Policy v2 gating semantics matching [write_policy.py](../src/minesweeper_sdk/write_policy.py) and [models.py](../src/minesweeper_sdk/models.py).",
        "",
        "| SafetyClass | Policy v1 (Before M34) | Policy v2 (M34) | Delta | Notes |",
        "|---|---:|---:|---:|---|",
        f"| `PublicReadOnly` | {by_v1.get('PublicReadOnly', 0)} | {by_v2['PublicReadOnly']} | +{by_v2['PublicReadOnly'] - by_v1.get('PublicReadOnly', 0)} | Adds `AnalyseBoardWS`, `SyncLobbyStateWS` |",
        f"| `SessionScoped` | {by_v1.get('SessionScoped', 0)} | {by_v2['SessionScoped']} | +{by_v2['SessionScoped'] - by_v1.get('SessionScoped', 0)} | Adds `InitBillingWS`, `InitChatWS` |",
        f"| `StateChanging` | {by_v1.get('StateChanging', 0)} | {by_v2['StateChanging']} | +{by_v2['StateChanging'] - by_v1.get('StateChanging', 0)} | Adds 12 former `Unknown` mutators |",
        f"| `Sensitive` | {by_v1.get('Sensitive', 0)} | {by_v2['Sensitive']} | 0 | 19 `sensitive_account` + `SendMessageWS` + `DeleteAccountWS` |",
        f"| `Administrative` | {by_v1.get('Administrative', 0)} | {by_v2['Administrative']} | 0 | All 48 hard-denied (`permanently_forbidden`) |",
        f"| `Unknown` | {by_v1.get('Unknown', 0)} | {by_v2['Unknown']} | -{by_v1.get('Unknown', 0)} | **Eliminated** |",
        f"| **Total** | **{summary['total_controllers']}** | **{summary['total_controllers']}** | **0** | **{summary['safe_read_and_session']} safe read/session; {summary['non_read_controllers']} non-read** |",
        "",
        "### Non-Read Risk Tier Summary (155 Controllers)",
        "",
        "| Risk Tier | Count | `StateChanging` | `Sensitive` | `Administrative` | Retry-Safe | Recommended Status |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]

    for tier in TIER_ORDER:
        entries = [e for e in data["controllers"] if e["risk_tier"] == tier]
        sc_c = sum(1 for e in entries if e["safety_class"] == "StateChanging")
        se_c = sum(1 for e in entries if e["safety_class"] == "Sensitive")
        ad_c = sum(1 for e in entries if e["safety_class"] == "Administrative")
        rs_c = sum(1 for e in entries if e["retry_safe"])
        status = TIER_POLICY_META[tier]["recommended_sdk_status"]
        lines.append(f"| `{tier}` | {len(entries)} | {sc_c} | {se_c} | {ad_c} | {rs_c} | `{status}` |")

    lines.extend(
        [
            "",
            "## 2. Reclassification Record: 16 Former `Unknown` Controllers",
            "",
            "All 16 controllers previously left `Unknown` by legacy v1 prefix heuristics (documented in [HANDOFF_M31_API_INVENTORY_AUDIT.md](dev/HANDOFF_M31_API_INVENTORY_AUDIT.md) and [API_INVENTORY_AUDIT.json](../discovery/API_INVENTORY_AUDIT.json)) are now explicitly classified based on static inspection of [index-1064.js](../assets/index-1064.js) and `protocol/controllers/*.json`:",
            "",
            "- **12 -> `StateChanging`** (`high_risk_financial`: 7, `gameplay_and_progression`: 5)",
            "- **2 -> `PublicReadOnly`** (`AnalyseBoardWS`, `SyncLobbyStateWS`)",
            "- **2 -> `SessionScoped`** (`InitBillingWS`, `InitChatWS`)",
            "",
            "| Controller | v1 Class | M34 `SafetyClass` | Risk Tier | Role | Request Fields | Rationale |",
            "|---|---|---|---|---|---|---|",
        ]
    )

    for item in data["reclassified_former_unknown"]:
        lines.append(
            f"| `{item['controller']}` | `{item['previous_safety_class']}` | `{item['new_safety_class']}` | `{item['risk_tier']}` | `{item['role']}` | {_fmt_fields(item['request_fields'])} | {item['rationale']} |"
        )

    lines.extend(
        [
            "",
            "## 3. Dedicated Marketplace & Trading Write Assessment",
            "",
            "This section directly addresses the gaps identified in `msw-market-agent/docs/SELL_API_RESEARCH.md` across all 7 marketplace and P2P exchange mutating controllers. **Note:** No controller is named `Sell*`; `SaveTradeWS` is the listing-creation/update candidate invoked from `SellingDialog`. Unlike the earlier 2026-12-03 research note, companion read endpoints `GetNewTradeDataWS` and `GetBestOfferTradeWS` are now `runtime-response-verified` in `protocol/controllers/` (see [HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md](dev/HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md)).",
            "",
            "### Trading & Exchange Controller Matrix",
            "",
            "| Controller | `SafetyClass` | Risk Tier | Runtime | Request Fields | Reversibility | Retry-Safe | Observed Response (Static) |",
            "|---|---|---|---|---|---|---|---|",
        ]
    )

    for item in data["marketplace_and_trading_assessment"]["controllers"]:
        lines.append(
            f"| [`{item['controller']}`](../protocol/controllers/{item['controller']}.json) | `{item['safety_class']}` | `{item['risk_tier']}` | `{item['runtime_status']}` | {_fmt_fields(item['request_fields'])} | `{item['reversibility']}` | `{item['retry_safe']}` | {item['observed_response']} |"
        )

    lines.extend(["", "### Detailed Semantics, Reversibility & Idempotency Notes", ""])
    for item in data["marketplace_and_trading_assessment"]["controllers"]:
        lines.extend(
            [
                f"- **`{item['controller']}`** (`{item['static_callsite']}`): {item['semantics']} **Idempotency:** {item['idempotency_note']} **Reversibility:** {item['reversibility_note']}",
            ]
        )

    lines.extend(
        [
            "",
            "### ConfirmExchangeWS Reclassification Highlight",
            "",
            "`ConfirmExchangeWS` was previously `Unknown` under Safety Policy v1 solely because the prefix `Confirm` was absent from the loader heuristic list. In M34 it is explicitly reclassified to `StateChanging` / `high_risk_financial` (`irreversible`, `retry_safe=False`). It passes the full `exchangeData` snapshot for optimistic concurrency (`exchangeWasChanged`) but provides no client idempotency key.",
            "",
            "### Seven Mandatory Preconditions Before Any Future Write Wrapper",
            "",
        ]
    )

    for idx, cond in enumerate(data["marketplace_and_trading_assessment"]["mandatory_preconditions"], start=1):
        lines.append(f"{idx}. {cond}")

    lines.extend(
        [
            "",
            "## 4. Assessment by Risk Tier (All 155 Non-Read Controllers)",
            "",
        ]
    )

    tier_titles = {
        "high_risk_financial": "4.1 `high_risk_financial` (32 Controllers)",
        "gameplay_and_progression": "4.2 `gameplay_and_progression` (36 Controllers)",
        "low_risk_state": "4.3 `low_risk_state` (19 Controllers)",
        "sensitive_account": "4.4 `sensitive_account` (19 Controllers)",
        "permanently_forbidden": "4.5 `permanently_forbidden` (49 Controllers: 48 Administrative + DeleteAccountWS)",
    }

    for tier in TIER_ORDER:
        meta = TIER_POLICY_META[tier]
        entries = [e for e in data["controllers"] if e["risk_tier"] == tier]
        gates = ", ".join(f"`{g}`" for g in meta["required_gates"])
        lines.extend(
            [
                f"### {tier_titles[tier]}",
                "",
                f"{meta['summary']}",
                "",
                f"- **Recommended SDK status:** `{meta['recommended_sdk_status']}`",
                f"- **Required gates:** {gates}",
                "",
                "| Controller | Role | `SafetyClass` | Comm Class | Request Kind | Reversibility | Retry-Safe |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for e in entries:
            lines.append(
                f"| `{e['controller']}` | `{e['role']}` | `{e['safety_class']}` | `{e['communication_class']}` | `{e['request_kind']}` | `{e['reversibility']}` | `{e['retry_safe']}` |"
            )
        lines.append("")

    # Double-check all counts match table headers.
    assert by_tier["high_risk_financial"] == 32
    assert by_tier["gameplay_and_progression"] == 36
    assert by_tier["low_risk_state"] == 19
    assert by_tier["sensitive_account"] == 19
    assert by_tier["permanently_forbidden"] == 49
    assert by_ctrl["DeleteAccountWS"]["risk_tier"] == "permanently_forbidden"
    assert by_ctrl["SendMessageWS"]["safety_class"] == "Sensitive"
    assert by_ctrl["SendMessageWS"]["risk_tier"] == "gameplay_and_progression"

    lines.extend(
        [
            "## 5. Side-Effect Caution Reads & Caution-Flag Read Parameters",
            "",
            "### 5.1 Five `side_effect_caution` Read-Like `Check*` Endpoints",
            "",
            "These 5 endpoints retain read-like `SafetyClass` classifications (`PublicReadOnly` or `SessionScoped`) in the catalog, but static inspection of `assets/index-1064.js` shows reward/completion dialog or settlement hooks. Under Safety Policy v2 they are tagged `WriteRiskTier.SIDE_EFFECT_CAUTION` and must not be auto-invoked during live read-only sweeps.",
            "",
            "| Controller | `SafetyClass` | Role | Request Fields | Static Evidence | Caution Reason |",
            "|---|---|---|---|---|---|",
        ]
    )

    for item in data["side_effect_caution_reads"]:
        lines.append(
            f"| [`{item['controller']}`](../protocol/controllers/{item['controller']}.json) | `{item['safety_class']}` | `{item['role']}` | {_fmt_fields(item['request_fields'])} | `{item['static_evidence']}` | {item['reason']} |"
        )

    lines.extend(
        [
            "",
            "### 5.2 Two Caution-Flag Read Parameters",
            "",
            "| Controller | SDK Param | Protocol Field | Safe Default | Caution Value | Static Evidence | Reason & Policy |",
            "|---|---|---|---|---|---|---|",
        ]
    )

    for item in data["caution_flag_reads"]:
        lines.append(
            f"| [`{item['controller']}`](../protocol/controllers/{item['controller']}.json) | `{item['sdk_parameter']}` | `{item['protocol_field']}` | `{item['safe_default']}` | `{item['caution_value']}` | `{item['static_evidence']}` | {item['reason']} {item['policy']} |"
        )

    lines.extend(
        [
            "",
            "## 6. Explicit Policy Decision (Safety Policy v2)",
            "",
            "- **Keep ALL mutating domain wrappers unexposed by default.** Neither the SDK domain services nor downstream MCP servers should expose `StateChanging`, `Sensitive`, or `Administrative` mutators as default callable tools.",
            "- **Opt-in only per controller via `WritePolicyConfig` (`Safety Policy v2`).** Callers must explicitly construct a `WritePolicyConfig` in [write_policy.py](../src/minesweeper_sdk/write_policy.py) with the narrowest required tier flag:",
            "  - `low_risk_state`: `allow_low_risk_state=True`",
            "  - `gameplay_and_progression`: `allow_gameplay_and_progression=True`",
            "  - `high_risk_financial`: `allow_financial_writes=True` **AND** explicit controller name in `allowed_controllers` (tier flag alone is insufficient)",
            "- **Hard-denied unconditionally:** All `48 Administrative` controllers plus `DeleteAccountWS` (`49` total) are `permanently_forbidden` and cannot be bypassed via `allowed_controllers` or `allow_unsafe=True`.",
            "- **Dry-run & auditability:** Use `dry_run=True` and `audit_hook` on `WritePolicyConfig` before enabling any controlled write experiment.",
            "- **No automatic retries on non-idempotent writes:** Only the `9` idempotent `low_risk_state` preference/marker controllers carry `retry_safe=True`; all financial, trading, gameplay, and sensitive controllers are `retry_safe=False`.",
            "",
            "## 7. Related Artifacts",
            "",
            "- [WRITE_API_ASSESSMENT.json](../discovery/WRITE_API_ASSESSMENT.json) — machine-readable per-controller assessment (155 non-read + 16 reclassified + 5 caution reads + 2 caution flags)",
            "- [API_INVENTORY_AUDIT.json](../discovery/API_INVENTORY_AUDIT.json) — full 254-controller M31 inventory baseline",
            "- [write_policy.py](../src/minesweeper_sdk/write_policy.py) — Safety Policy v2 runtime enforcement module",
            "- [HANDOFF_M31_API_INVENTORY_AUDIT.md](dev/HANDOFF_M31_API_INVENTORY_AUDIT.md) — original 16 `Unknown` safety audit",
            "- [HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md](dev/HANDOFF_M33_EVENTS_PROTOCOL_AND_BUILD_1089.md) — build `1089` protocol sync",
            "",
        ]
    )

    return "\n".join(lines)


def main() -> int:
    data = build_assessment(ROOT)
    json_path = ROOT / "discovery" / "WRITE_API_ASSESSMENT.json"
    md_path = ROOT / "docs" / "WRITE_API_ASSESSMENT.md"

    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(data), encoding="utf-8")

    s = data["summary"]
    print(
        f"Generated {json_path.relative_to(ROOT)} and {md_path.relative_to(ROOT)}: "
        f"total={s['total_controllers']}, safe={s['safe_read_and_session']}, "
        f"non_read={s['non_read_controllers']}, unknown={s['unknown_after']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
