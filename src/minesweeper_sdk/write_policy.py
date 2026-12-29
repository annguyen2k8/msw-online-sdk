"""Write-API risk classification, policy gating, and safety profiles."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .models import ControllerMetadata, SafetyClass


class WriteRiskTier(StrEnum):
    """Granular write-safety risk tiers layered above legacy SafetyClass."""

    READ_ONLY = "read_only"
    SIDE_EFFECT_CAUTION = "side_effect_caution"
    LOW_RISK_STATE = "low_risk_state"
    GAMEPLAY_AND_PROGRESSION = "gameplay_and_progression"
    HIGH_RISK_FINANCIAL = "high_risk_financial"
    SENSITIVE_ACCOUNT = "sensitive_account"
    PERMANENTLY_FORBIDDEN = "permanently_forbidden"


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


@dataclass(frozen=True, slots=True)
class WritePolicyDecision:
    """Result of evaluating a controller call against write policy."""

    controller: str
    allowed: bool
    risk_tier: WriteRiskTier
    safety_class: SafetyClass
    reason: str
    requires_explicit_allowlist: bool
    reversibility: str
    retry_safe: bool
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class WritePolicyConfig:
    """Explicit opt-in configuration for write-API gating and dry-run auditing."""

    allow_low_risk_state: bool = False
    allow_gameplay_and_progression: bool = False
    allow_financial_writes: bool = False
    allowed_controllers: frozenset[str] = frozenset()
    dry_run: bool = False
    strict_validation: bool = True
    audit_hook: Callable[[dict[str, Any]], None] | None = None


def classify_write_risk(controller: str, safety_class: SafetyClass) -> WriteRiskTier:
    """Classify a controller into a granular WriteRiskTier (fail-closed)."""
    if safety_class == SafetyClass.ADMINISTRATIVE or controller in PERMANENTLY_FORBIDDEN_CONTROLLERS:
        return WriteRiskTier.PERMANENTLY_FORBIDDEN
    if controller in HIGH_RISK_FINANCIAL_CONTROLLERS:
        return WriteRiskTier.HIGH_RISK_FINANCIAL
    if controller in GAMEPLAY_AND_PROGRESSION_CONTROLLERS:
        return WriteRiskTier.GAMEPLAY_AND_PROGRESSION
    if controller in LOW_RISK_STATE_CONTROLLERS:
        return WriteRiskTier.LOW_RISK_STATE
    if controller in SENSITIVE_ACCOUNT_CONTROLLERS:
        return WriteRiskTier.SENSITIVE_ACCOUNT
    if controller in SIDE_EFFECT_CAUTION_CONTROLLERS:
        return WriteRiskTier.SIDE_EFFECT_CAUTION
    if safety_class in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED):
        return WriteRiskTier.READ_ONLY
    if safety_class == SafetyClass.SENSITIVE:
        return WriteRiskTier.SENSITIVE_ACCOUNT
    return WriteRiskTier.HIGH_RISK_FINANCIAL


def get_controller_reversibility(controller: str, risk_tier: WriteRiskTier) -> str:
    """Return the documented reversibility label for a controller."""
    if controller in _IRREVERSIBLE_CONTROLLERS:
        return "irreversible"
    if controller in _PARTIALLY_REVERSIBLE_CONTROLLERS:
        return "partially_reversible"
    if controller in _REVERSIBLE_CONTROLLERS:
        return "reversible"
    if risk_tier == WriteRiskTier.READ_ONLY:
        return "read_only"
    return "unknown"


def is_controller_retry_safe(controller: str, risk_tier: WriteRiskTier) -> bool:
    """Return whether automatically retrying a controller call is considered safe."""
    if risk_tier == WriteRiskTier.READ_ONLY:
        return True
    if risk_tier == WriteRiskTier.LOW_RISK_STATE:
        return controller in _REVERSIBLE_LOW_RISK_RETRY_SAFE
    return False


def evaluate_write_policy(
    meta: ControllerMetadata,
    policy: WritePolicyConfig | None,
    *,
    allow_state_changing: bool = False,
    allow_unsafe: bool = False,
) -> WritePolicyDecision:
    """Evaluate whether invoking `meta` is permitted under the active policy."""
    tier = classify_write_risk(meta.controller, meta.safety_class)
    reversibility = get_controller_reversibility(meta.controller, tier)
    retry_safe = is_controller_retry_safe(meta.controller, tier)
    requires_allowlist = tier == WriteRiskTier.HIGH_RISK_FINANCIAL

    if policy is None:
        if allow_unsafe:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=True,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason="Allowed by legacy allow_unsafe=True",
                requires_explicit_allowlist=requires_allowlist,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=False,
            )
        if meta.safety_class in (SafetyClass.ADMINISTRATIVE, SafetyClass.SENSITIVE, SafetyClass.UNKNOWN):
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is blocked (safety_class={meta.safety_class.value})",
                requires_explicit_allowlist=requires_allowlist,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=False,
            )
        if meta.safety_class == SafetyClass.STATE_CHANGING and not allow_state_changing:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is state-changing; set allow_state_changing=True to enable",
                requires_explicit_allowlist=requires_allowlist,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=False,
            )
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason="Allowed by legacy safety rules",
            requires_explicit_allowlist=requires_allowlist,
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=False,
        )

    dry_run = bool(policy.dry_run)

    if tier == WriteRiskTier.PERMANENTLY_FORBIDDEN:
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=False,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Controller '{meta.controller}' is permanently forbidden by write policy",
            requires_explicit_allowlist=False,
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    if tier in (WriteRiskTier.READ_ONLY, WriteRiskTier.SIDE_EFFECT_CAUTION) and meta.safety_class in (
        SafetyClass.PUBLIC_READ_ONLY,
        SafetyClass.SESSION_SCOPED,
    ):
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Allowed ({tier.value})",
            requires_explicit_allowlist=False,
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    if tier == WriteRiskTier.HIGH_RISK_FINANCIAL:
        if not policy.allow_financial_writes:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is high-risk financial; set allow_financial_writes=True and allowlist it",
                requires_explicit_allowlist=True,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        if meta.controller not in policy.allowed_controllers:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is high-risk financial and must be explicitly listed in allowed_controllers",
                requires_explicit_allowlist=True,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Allowed high-risk financial write via explicit allowlist (dry_run={dry_run})",
            requires_explicit_allowlist=True,
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    if tier == WriteRiskTier.GAMEPLAY_AND_PROGRESSION:
        if not policy.allow_gameplay_and_progression:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' requires allow_gameplay_and_progression=True",
                requires_explicit_allowlist=False,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        if meta.safety_class == SafetyClass.SENSITIVE and not allow_unsafe:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is sensitive gameplay write; requires both allow_gameplay_and_progression=True and allow_unsafe=True",
                requires_explicit_allowlist=False,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        if policy.allowed_controllers and meta.controller not in policy.allowed_controllers:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is not listed in allowed_controllers",
                requires_explicit_allowlist=True,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Allowed gameplay/progression write (dry_run={dry_run})",
            requires_explicit_allowlist=bool(policy.allowed_controllers),
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    if tier == WriteRiskTier.LOW_RISK_STATE:
        if not policy.allow_low_risk_state:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' requires allow_low_risk_state=True",
                requires_explicit_allowlist=False,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        if policy.allowed_controllers and meta.controller not in policy.allowed_controllers:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is not listed in allowed_controllers",
                requires_explicit_allowlist=True,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Allowed low-risk state write (dry_run={dry_run})",
            requires_explicit_allowlist=bool(policy.allowed_controllers),
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    if tier == WriteRiskTier.SENSITIVE_ACCOUNT:
        if not allow_unsafe:
            return WritePolicyDecision(
                controller=meta.controller,
                allowed=False,
                risk_tier=tier,
                safety_class=meta.safety_class,
                reason=f"Controller '{meta.controller}' is sensitive account operation; requires allow_unsafe=True",
                requires_explicit_allowlist=False,
                reversibility=reversibility,
                retry_safe=retry_safe,
                dry_run=dry_run,
            )
        return WritePolicyDecision(
            controller=meta.controller,
            allowed=True,
            risk_tier=tier,
            safety_class=meta.safety_class,
            reason=f"Allowed sensitive account operation via allow_unsafe=True (dry_run={dry_run})",
            requires_explicit_allowlist=False,
            reversibility=reversibility,
            retry_safe=retry_safe,
            dry_run=dry_run,
        )

    return WritePolicyDecision(
        controller=meta.controller,
        allowed=False,
        risk_tier=tier,
        safety_class=meta.safety_class,
        reason=f"Controller '{meta.controller}' is blocked by fail-closed write policy",
        requires_explicit_allowlist=requires_allowlist,
        reversibility=reversibility,
        retry_safe=retry_safe,
        dry_run=dry_run,
    )


def describe_controller_write_profile(meta: ControllerMetadata) -> dict[str, Any]:
    """Return a non-secret write-safety metadata profile for a controller."""
    tier = classify_write_risk(meta.controller, meta.safety_class)
    return {
        "controller": meta.controller,
        "role": meta.role,
        "category": meta.category,
        "safety_class": meta.safety_class.value,
        "risk_tier": tier.value,
        "request_kind": meta.request_kind,
        "mapping_completeness": meta.mapping_completeness,
        "reversibility": get_controller_reversibility(meta.controller, tier),
        "retry_safe": is_controller_retry_safe(meta.controller, tier),
        "requires_explicit_allowlist": tier == WriteRiskTier.HIGH_RISK_FINANCIAL,
        "skip_rate_limit": meta.skip_rate_limit,
        "closes_session": meta.closes_session,
        "sensitive_request": meta.sensitive_request,
        "default_allowed_with_policy": tier in (WriteRiskTier.READ_ONLY, WriteRiskTier.SIDE_EFFECT_CAUTION)
        and meta.safety_class in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED),
    }
