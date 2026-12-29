"""Unit tests for M34 reclassification of the 16 former SafetyClass.UNKNOWN controllers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import MinesweeperClient, RPCResponse
from minesweeper_sdk.exceptions import ValidationError
from minesweeper_sdk.models import SafetyClass
from minesweeper_sdk.schemas.loader import SchemaLoader

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

MUTATING_OR_FINANCIAL = (
    "ConfirmExchangeWS",
    "MakeVipPurchaseWS",
    "ChangeShopGemWS",
    "ChangeShopPropertyWS",
    "ChangeEventShopGemWS",
    "ChangeEventShopPropertyWS",
    "ChangeSpecialOfferProductWS",
    "ChangeLobbyWS",
    "DeleteFriendQuestWS",
    "DowngradeQuestWS",
    "NewGameWS",
    "GameClickWS",
)

PUBLIC_READ_ONLY_RECLASSIFIED = (
    "AnalyseBoardWS",
    "SyncLobbyStateWS",
)

SESSION_SCOPED_RECLASSIFIED = (
    "InitBillingWS",
    "InitChatWS",
)


def _stub(
    client: MinesweeperClient,
    responses: dict[str, tuple[str, Any] | None],
) -> list[tuple[str, Any, dict[str, Any]]]:
    calls: list[tuple[str, Any, dict[str, Any]]] = []

    async def fake_call_rpc(controller: str, params: Any = None, **kwargs: Any) -> RPCResponse | None:
        calls.append((controller, params, kwargs))
        if controller not in responses:
            raise AssertionError(f"unexpected controller {controller}: {params}")
        entry = responses[controller]
        if entry is None:
            return None
        ev, payload = entry
        return RPCResponse(controller=controller, req_id=1, event_name=ev, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    return calls


def test_zero_unknown_controllers_and_exact_safety_counts() -> None:
    loader = SchemaLoader(REPO_ROOT)
    controllers = loader.load_controllers()

    assert len(controllers) == 254

    counts = Counter(c.safety_class for c in controllers.values())
    assert counts[SafetyClass.PUBLIC_READ_ONLY] == 78
    assert counts[SafetyClass.SESSION_SCOPED] == 21
    assert counts[SafetyClass.STATE_CHANGING] == 86
    assert counts[SafetyClass.SENSITIVE] == 21
    assert counts[SafetyClass.ADMINISTRATIVE] == 48
    assert counts[SafetyClass.UNKNOWN] == 0


def test_reclassified_controller_tiers() -> None:
    loader = SchemaLoader(REPO_ROOT)
    controllers = loader.load_controllers()

    for name in MUTATING_OR_FINANCIAL:
        meta = controllers[name]
        assert meta.safety_class is SafetyClass.STATE_CHANGING, name
        assert meta.is_safe_public is False, name

    for name in PUBLIC_READ_ONLY_RECLASSIFIED:
        meta = controllers[name]
        assert meta.safety_class is SafetyClass.PUBLIC_READ_ONLY, name
        assert meta.is_safe_public is True, name

    for name in SESSION_SCOPED_RECLASSIFIED:
        meta = controllers[name]
        assert meta.safety_class is SafetyClass.SESSION_SCOPED, name
        assert meta.is_safe_public is True, name

    assert controllers["AnalyseBoardWS"].role == "hint"
    assert controllers["SyncLobbyStateWS"].role == "main"
    assert controllers["InitBillingWS"].role == "main"
    assert controllers["InitChatWS"].role == "chat"


@pytest.mark.asyncio
async def test_multiplayer_sync_lobby_state() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {"SyncLobbyStateWS": ("ApiEvent", {"code": "ABCD", "players": []})},
    )

    result = await client.multiplayer.sync_lobby_state("  ABCD  ", timeout=4.5)
    assert result == {"code": "ABCD", "players": []}
    assert calls == [("SyncLobbyStateWS", {"code": "ABCD"}, {"timeout": 4.5})]

    for bad_code in ("", "   ", 123):
        with pytest.raises(ValidationError, match="code must be a non-empty string"):
            await client.multiplayer.sync_lobby_state(bad_code)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_gameplay_analyse_board() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {"AnalyseBoardWS": ("ApiEvent", {"safe": [1, 2]})},
    )

    result = await client.gameplay.analyse_board(42, timeout=3.0)
    assert result == {"safe": [1, 2]}
    assert calls == [("AnalyseBoardWS", {"gameId": 42}, {"timeout": 3.0})]

    for bad_id in (0, -5, True, "42"):
        with pytest.raises(ValidationError):
            await client.gameplay.analyse_board(bad_id)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_shop_get_billing_init_data() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {"InitBillingWS": ("ApiEvent", {"providers": ["stripe"]})},
    )

    result = await client.shop.get_billing_init_data(timeout=7.0)
    assert result == {"providers": ["stripe"]}
    assert calls == [("InitBillingWS", None, {"timeout": 7.0})]

    none_client = MinesweeperClient()
    _stub(none_client, {"InitBillingWS": None})
    assert await none_client.shop.get_billing_init_data() is None


@pytest.mark.asyncio
async def test_chat_init_chat() -> None:
    client = MinesweeperClient()
    calls = _stub(client, {"InitChatWS": None})

    await client.chat.init_chat()
    await client.chat.init_chat([1, 2], need_notes_channel=True, timeout=2.5)
    assert calls == [
        ("InitChatWS", {"generalChannels": [], "needNotesChannel": False}, {"expect_response": False, "timeout": None}),
        ("InitChatWS", {"generalChannels": [1, 2], "needNotesChannel": True}, {"expect_response": False, "timeout": 2.5}),
    ]

    for bad_channels in ("1,2", (1, 2), [1, "2"], [True], [1, False]):
        with pytest.raises(ValidationError, match="general_channels must be a list of ints or None"):
            await client.chat.init_chat(bad_channels)  # type: ignore[arg-type]
