"""Unit tests for M33 build-1089 catalog entries, safety tiers, and read-only wrappers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import MinesweeperClient, RPCResponse
from minesweeper_sdk.config import CLIENT_BUILD_VERSION
from minesweeper_sdk.exceptions import ValidationError
from minesweeper_sdk.models import SafetyClass
from minesweeper_sdk.schemas.loader import SchemaLoader

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BUILD_1089_NAMES = (
    "AdminGetSameIpsWS",
    "GetAllTalentsWS",
    "GetGuessesWS",
    "GetWinChanceWS",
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


def test_client_build_version_is_1089() -> None:
    assert CLIENT_BUILD_VERSION == 1089


def test_schema_loader_loads_254_controllers_and_classifies_build_1089() -> None:
    loader = SchemaLoader(REPO_ROOT)
    controllers = loader.load_controllers()

    assert len(controllers) == 254

    admin_ctrl = controllers["AdminGetSameIpsWS"]
    assert admin_ctrl.role == "main"
    assert admin_ctrl.category == "moderation_and_admin"
    assert admin_ctrl.safety_class is SafetyClass.ADMINISTRATIVE
    assert admin_ctrl.is_safe_public is False

    talents_ctrl = controllers["GetAllTalentsWS"]
    assert talents_ctrl.role == "main"
    assert talents_ctrl.category == "general"
    assert talents_ctrl.safety_class is SafetyClass.PUBLIC_READ_ONLY
    assert talents_ctrl.is_safe_public is True

    guesses_ctrl = controllers["GetGuessesWS"]
    assert guesses_ctrl.role == "hint"
    assert guesses_ctrl.category == "hints"
    assert guesses_ctrl.safety_class is SafetyClass.PUBLIC_READ_ONLY
    assert guesses_ctrl.is_safe_public is True

    win_chance_ctrl = controllers["GetWinChanceWS"]
    assert win_chance_ctrl.role == "hint"
    assert win_chance_ctrl.category == "hints"
    assert win_chance_ctrl.safety_class is SafetyClass.PUBLIC_READ_ONLY
    assert win_chance_ctrl.is_safe_public is True


def test_dual_mirror_equality_for_build_1089_schemas() -> None:
    proto_dir = REPO_ROOT / "protocol"
    mirror_dir = REPO_ROOT / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol"

    for name in BUILD_1089_NAMES:
        src = proto_dir / "controllers" / f"{name}.json"
        dst = mirror_dir / "controllers" / f"{name}.json"
        assert src.exists()
        assert dst.exists()
        assert json.loads(src.read_text(encoding="utf-8")) == json.loads(dst.read_text(encoding="utf-8"))

    for schema_file in ("REQUEST_SCHEMAS.json", "RESPONSE_SCHEMAS.json"):
        src_data = json.loads((proto_dir / schema_file).read_text(encoding="utf-8"))
        dst_data = json.loads((mirror_dir / schema_file).read_text(encoding="utf-8"))
        assert len(src_data) == 254
        assert src_data == dst_data
        for name in BUILD_1089_NAMES:
            assert name in src_data


@pytest.mark.asyncio
async def test_equipment_get_all_talents_wrapper() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "GetAllTalentsWS": ("ApiEvent", {"talents": [{"id": 1}]}),
        },
    )

    assert await client.equipment.get_all_talents(timeout=5.0) == {"talents": [{"id": 1}]}
    assert await client.equipment.get_all_talents({"page": 2}, timeout=6.0) == {"talents": [{"id": 1}]}
    assert calls == [
        ("GetAllTalentsWS", {}, {"timeout": 5.0}),
        ("GetAllTalentsWS", {"page": 2}, {"timeout": 6.0}),
    ]

    with pytest.raises(ValidationError, match="params must be a dict or None"):
        await client.equipment.get_all_talents("bad")  # type: ignore[arg-type]

    _stub(client, {"GetAllTalentsWS": None})
    assert await client.equipment.get_all_talents() is None

    _stub(client, {"GetAllTalentsWS": ("ApiEvent", ["not", "a", "dict"])})
    assert await client.equipment.get_all_talents() is None


@pytest.mark.asyncio
async def test_gameplay_get_guesses_and_win_chance_wrappers() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "GetGuessesWS": ("ApiEvent", {"guesses": [], "guessCalculationMs": 12}),
            "GetWinChanceWS": ("ApiEvent", {"probability": 0.75}),
        },
    )

    assert await client.gameplay.get_guesses(12345, timeout=4.0) == {"guesses": [], "guessCalculationMs": 12}
    assert await client.gameplay.get_win_chance(12345, timeout=5.0) == {"probability": 0.75}
    assert calls == [
        ("GetGuessesWS", {"gameId": 12345}, {"timeout": 4.0}),
        ("GetWinChanceWS", {"gameId": 12345}, {"timeout": 5.0}),
    ]

    for bad_id in (0, -1, True, "123"):
        with pytest.raises(ValidationError, match="game_id must be a positive integer"):
            await client.gameplay.get_guesses(bad_id)  # type: ignore[arg-type]
        with pytest.raises(ValidationError, match="game_id must be a positive integer"):
            await client.gameplay.get_win_chance(bad_id)  # type: ignore[arg-type]

    _stub(client, {"GetGuessesWS": None, "GetWinChanceWS": None})
    assert await client.gameplay.get_guesses(100) is None
    assert await client.gameplay.get_win_chance(100) is None

    _stub(client, {"GetGuessesWS": ("ApiEvent", "not-a-dict"), "GetWinChanceWS": ("ApiEvent", 0.5)})
    assert await client.gameplay.get_guesses(100) is None
    assert await client.gameplay.get_win_chance(100) is None
