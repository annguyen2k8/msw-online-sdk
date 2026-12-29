"""Unit tests for M34 write-API safety policy v2 and RPCDispatcher write guards."""

from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import (
    ClientConfig,
    MinesweeperClient,
    SafetyClass,
    UnsafeControllerError,
    ValidationError,
    WritePolicyConfig,
    WriteRiskTier,
    classify_write_risk,
    evaluate_write_policy,
)
from minesweeper_sdk.write_policy import (
    GAMEPLAY_AND_PROGRESSION_CONTROLLERS,
    HIGH_RISK_FINANCIAL_CONTROLLERS,
    LOW_RISK_STATE_CONTROLLERS,
    PERMANENTLY_FORBIDDEN_CONTROLLERS,
    SENSITIVE_ACCOUNT_CONTROLLERS,
    SIDE_EFFECT_CAUTION_CONTROLLERS,
    describe_controller_write_profile,
)

ROOT = Path(__file__).resolve().parents[2]


class _FakeTransport:
    def __init__(self) -> None:
        self.sent: list[tuple[str, Any]] = []

    async def send_event(self, event: str, payload: Any) -> None:
        self.sent.append((event, payload))


def _make_client(
    *,
    write_policy: WritePolicyConfig | None = None,
    allow_state_changing: bool = False,
    allow_unsafe: bool = False,
) -> MinesweeperClient:
    return MinesweeperClient(
        ClientConfig(
            protocol_root=ROOT,
            write_policy=write_policy,
            allow_state_changing=allow_state_changing,
            allow_unsafe_controllers=allow_unsafe,
            rate_limit_interval=0.0,
        )
    )


def test_all_254_controllers_classify_cleanly() -> None:
    client = _make_client()
    all_ctrls = client.controllers.list_all()
    assert len(all_ctrls) == 254

    seen_tiers: set[WriteRiskTier] = set()
    for meta in all_ctrls:
        tier = classify_write_risk(meta.controller, meta.safety_class)
        assert isinstance(tier, WriteRiskTier)
        seen_tiers.add(tier)

        profile = describe_controller_write_profile(meta)
        assert profile["controller"] == meta.controller
        assert profile["risk_tier"] == tier.value
        assert profile["reversibility"] in {
            "read_only",
            "reversible",
            "partially_reversible",
            "irreversible",
            "unknown",
        }
        assert isinstance(profile["retry_safe"], bool)
        if tier in (
            WriteRiskTier.HIGH_RISK_FINANCIAL,
            WriteRiskTier.SENSITIVE_ACCOUNT,
            WriteRiskTier.PERMANENTLY_FORBIDDEN,
        ):
            assert profile["retry_safe"] is False
        if tier == WriteRiskTier.READ_ONLY:
            assert profile["retry_safe"] is True
            assert profile["reversibility"] == "read_only"

    assert seen_tiers == set(WriteRiskTier)


def test_tier_sets_have_no_overlaps_and_exist_in_catalog() -> None:
    client = _make_client()
    catalog_names = {m.controller for m in client.controllers.list_all()}
    tier_sets = [
        SIDE_EFFECT_CAUTION_CONTROLLERS,
        LOW_RISK_STATE_CONTROLLERS,
        GAMEPLAY_AND_PROGRESSION_CONTROLLERS,
        HIGH_RISK_FINANCIAL_CONTROLLERS,
        SENSITIVE_ACCOUNT_CONTROLLERS,
        PERMANENTLY_FORBIDDEN_CONTROLLERS,
    ]
    combined: set[str] = set()
    for s in tier_sets:
        assert s.issubset(catalog_names)
        assert combined.isdisjoint(s)
        combined.update(s)


def test_unknown_controllers_fail_closed_to_high_risk_financial() -> None:
    assert classify_write_risk("HypotheticalUnknownWS", SafetyClass.UNKNOWN) == WriteRiskTier.HIGH_RISK_FINANCIAL
    assert (
        classify_write_risk("HypotheticalStateChangingWS", SafetyClass.STATE_CHANGING)
        == WriteRiskTier.HIGH_RISK_FINANCIAL
    )
    assert classify_write_risk("HypotheticalSensitiveWS", SafetyClass.SENSITIVE) == WriteRiskTier.SENSITIVE_ACCOUNT
    assert classify_write_risk("HypotheticalAdminWS", SafetyClass.ADMINISTRATIVE) == WriteRiskTier.PERMANENTLY_FORBIDDEN
    assert classify_write_risk("HypotheticalReadWS", SafetyClass.PUBLIC_READ_ONLY) == WriteRiskTier.READ_ONLY
    assert classify_write_risk("HypotheticalSessionWS", SafetyClass.SESSION_SCOPED) == WriteRiskTier.READ_ONLY


def test_side_effect_caution_allowed_by_default_and_not_retry_safe() -> None:
    client = _make_client(write_policy=WritePolicyConfig())
    for name in sorted(SIDE_EFFECT_CAUTION_CONTROLLERS):
        meta = client.get_controller(name)
        decision = evaluate_write_policy(meta, WritePolicyConfig())
        assert decision.allowed is True
        assert decision.risk_tier == WriteRiskTier.SIDE_EFFECT_CAUTION
        assert decision.retry_safe is False


def test_legacy_backward_compatibility_when_write_policy_is_none() -> None:
    client = _make_client(write_policy=None, allow_state_changing=False, allow_unsafe=False)

    # _check_safety signature preserved
    with pytest.raises(UnsafeControllerError, match="state-changing"):
        client.rpc._check_safety("BuyStoreSlotWS", SafetyClass.STATE_CHANGING)
    with pytest.raises(UnsafeControllerError, match="blocked"):
        client.rpc._check_safety("AdminGetDataWS", SafetyClass.ADMINISTRATIVE)

    # evaluate_write_policy matches legacy behavior
    buy_meta = client.get_controller("BuyStoreSlotWS")
    assert evaluate_write_policy(buy_meta, None).allowed is False
    assert evaluate_write_policy(buy_meta, None, allow_state_changing=True).allowed is True

    admin_meta = client.get_controller("AdminGetDataWS")
    assert evaluate_write_policy(admin_meta, None).allowed is False
    assert evaluate_write_policy(admin_meta, None, allow_unsafe=True).allowed is True


def test_permanently_forbidden_always_blocked() -> None:
    client = _make_client()
    forbidden_names = ("AdminGetDataWS", "DeleteAccountWS")
    permissive = WritePolicyConfig(
        allow_low_risk_state=True,
        allow_gameplay_and_progression=True,
        allow_financial_writes=True,
        allowed_controllers=frozenset(forbidden_names),
    )
    for name in forbidden_names:
        meta = client.get_controller(name)
        decision = evaluate_write_policy(
            meta,
            permissive,
            allow_state_changing=True,
            allow_unsafe=True,
        )
        assert decision.allowed is False
        assert decision.risk_tier == WriteRiskTier.PERMANENTLY_FORBIDDEN
        assert "permanently forbidden" in decision.reason.lower()


@pytest.mark.parametrize(
    "controller",
    [
        "BuyTradeWS",
        "SaveTradeWS",
        "ConfirmExchangeWS",
        "MakeVipPurchaseWS",
        "BurnItemWS",
        "PayWithWalletWS",
    ],
)
def test_high_risk_financial_requires_flag_and_explicit_allowlist(controller: str) -> None:
    client = _make_client()
    meta = client.get_controller(controller)

    # Default policy denies
    d0 = evaluate_write_policy(meta, WritePolicyConfig())
    assert d0.allowed is False
    assert d0.risk_tier == WriteRiskTier.HIGH_RISK_FINANCIAL
    assert d0.requires_explicit_allowlist is True

    # Flag alone without allowlist denies
    d1 = evaluate_write_policy(meta, WritePolicyConfig(allow_financial_writes=True))
    assert d1.allowed is False
    assert d1.requires_explicit_allowlist is True

    # Allowlist alone without flag denies
    d2 = evaluate_write_policy(meta, WritePolicyConfig(allowed_controllers=frozenset({controller})))
    assert d2.allowed is False

    # Both flag and allowlist allow
    d3 = evaluate_write_policy(
        meta,
        WritePolicyConfig(
            allow_financial_writes=True,
            allowed_controllers=frozenset({controller}),
        ),
    )
    assert d3.allowed is True
    assert d3.requires_explicit_allowlist is True


def test_gameplay_and_progression_and_send_message_double_gate() -> None:
    client = _make_client()
    quest_meta = client.get_controller("CollectQuestWS")
    assert evaluate_write_policy(quest_meta, WritePolicyConfig()).allowed is False
    assert (
        evaluate_write_policy(
            quest_meta,
            WritePolicyConfig(allow_gameplay_and_progression=True),
        ).allowed
        is True
    )
    # When allowed_controllers is non-empty, controller must be in it
    assert (
        evaluate_write_policy(
            quest_meta,
            WritePolicyConfig(
                allow_gameplay_and_progression=True,
                allowed_controllers=frozenset({"NewGameWS"}),
            ),
        ).allowed
        is False
    )

    # SendMessageWS is Sensitive in loader.py AND GAMEPLAY_AND_PROGRESSION
    send_meta = client.get_controller("SendMessageWS")
    assert send_meta.safety_class == SafetyClass.SENSITIVE
    assert (
        evaluate_write_policy(
            send_meta,
            WritePolicyConfig(allow_gameplay_and_progression=True),
            allow_unsafe=False,
        ).allowed
        is False
    )
    assert (
        evaluate_write_policy(
            send_meta,
            WritePolicyConfig(allow_gameplay_and_progression=True),
            allow_unsafe=True,
        ).allowed
        is True
    )


def test_low_risk_state_and_sensitive_account_policies() -> None:
    client = _make_client()

    fav_meta = client.get_controller("SetFriendFavoriteWS")
    assert evaluate_write_policy(fav_meta, WritePolicyConfig()).allowed is False
    d_fav = evaluate_write_policy(fav_meta, WritePolicyConfig(allow_low_risk_state=True))
    assert d_fav.allowed is True
    assert d_fav.risk_tier == WriteRiskTier.LOW_RISK_STATE
    assert d_fav.retry_safe is True
    assert (
        evaluate_write_policy(
            fav_meta,
            WritePolicyConfig(
                allow_low_risk_state=True,
                allowed_controllers=frozenset({"MarkMessageWS"}),
            ),
        ).allowed
        is False
    )

    profile_meta = client.get_controller("UpdateProfileWS")
    d_prof_denied = evaluate_write_policy(profile_meta, WritePolicyConfig(allow_financial_writes=True))
    assert d_prof_denied.allowed is False
    assert d_prof_denied.risk_tier == WriteRiskTier.SENSITIVE_ACCOUNT
    d_prof_allowed = evaluate_write_policy(profile_meta, WritePolicyConfig(), allow_unsafe=True)
    assert d_prof_allowed.allowed is True


@pytest.mark.asyncio
async def test_dispatcher_dry_run_blocks_send_and_sanitizes_audit_hook() -> None:
    audit_events: list[dict[str, Any]] = []
    policy = WritePolicyConfig(
        allow_financial_writes=True,
        allowed_controllers=frozenset({"SaveTradeWS"}),
        dry_run=True,
        strict_validation=True,
        audit_hook=audit_events.append,
    )
    client = _make_client(write_policy=policy)
    transport = _FakeTransport()

    secret_price = 987654321
    resp = await client.rpc.call(
        controller="SaveTradeWS",
        params={"itemType": 1001, "amount": 2, "price": secret_price},
        node="main1",
        transport=transport,  # type: ignore[arg-type]
    )
    assert resp is None
    assert transport.sent == []
    assert len(audit_events) == 1
    event = audit_events[0]
    assert event == {
        "controller": "SaveTradeWS",
        "role": "main",
        "risk_tier": WriteRiskTier.HIGH_RISK_FINANCIAL.value,
        "dry_run": True,
        "param_keys": ["amount", "itemType", "price"],
    }
    assert str(secret_price) not in str(event)
    assert "1001" not in str(event)


@pytest.mark.asyncio
async def test_dispatcher_read_only_skips_audit_and_dry_run() -> None:
    audit_events: list[dict[str, Any]] = []
    policy = WritePolicyConfig(dry_run=True, audit_hook=audit_events.append)
    client = _make_client(write_policy=policy)
    transport = _FakeTransport()

    resp = await client.rpc.call(
        controller="GetRanksTableWS",
        params=None,
        node="main1",
        transport=transport,  # type: ignore[arg-type]
        expect_response=False,
    )
    assert resp is None
    assert len(transport.sent) == 1
    assert audit_events == []


@pytest.mark.asyncio
async def test_dispatcher_strict_validation_rejects_missing_required_fields() -> None:
    policy_strict = WritePolicyConfig(
        allow_financial_writes=True,
        allowed_controllers=frozenset({"SaveTradeWS"}),
        dry_run=True,
        strict_validation=True,
    )
    client = _make_client(write_policy=policy_strict)
    transport = _FakeTransport()

    with pytest.raises(ValidationError, match="price"):
        await client.rpc.call(
            controller="SaveTradeWS",
            params={"itemType": 1001, "amount": 2},
            node="main1",
            transport=transport,  # type: ignore[arg-type]
        )
    assert transport.sent == []

    # With strict_validation=False, missing optional/required field is permitted in dry-run
    policy_relaxed = WritePolicyConfig(
        allow_financial_writes=True,
        allowed_controllers=frozenset({"SaveTradeWS"}),
        dry_run=True,
        strict_validation=False,
    )
    client_relaxed = _make_client(write_policy=policy_relaxed)
    res = await client_relaxed.rpc.call(
        controller="SaveTradeWS",
        params={"itemType": 1001, "amount": 2},
        node="main1",
        transport=transport,  # type: ignore[arg-type]
    )
    assert res is None
    assert transport.sent == []


@pytest.mark.asyncio
async def test_dispatcher_blocks_disallowed_write_before_send() -> None:
    client = _make_client(write_policy=WritePolicyConfig())
    transport = _FakeTransport()

    with pytest.raises(UnsafeControllerError, match="high-risk financial"):
        await client.rpc.call(
            controller="BuyTradeWS",
            params={"tradeId": 1, "amount": 1, "expectedPrice": 10, "bestOffer": True},
            node="main1",
            transport=transport,  # type: ignore[arg-type]
        )
    assert transport.sent == []
