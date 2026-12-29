"""Unit tests for M32 bool-exclusion edge cases, null coercion, and Account/Marketplace Wave 2A/2B APIs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import (
    AuthorizationError,
    MinesweeperClient,
    RPCResponse,
    TablePage,
    ValidationError,
)
from minesweeper_sdk.auth.post_2fa import PendingPost2FAAuthorization
from minesweeper_sdk.auth.session import TwoFactorChallenge
from minesweeper_sdk.server_selection import GameServerCatalog


def _stub_rpc(
    client: MinesweeperClient,
    responses: dict[str, tuple[str, Any]],
) -> list[tuple[str, Any, float | None]]:
    calls: list[tuple[str, Any, float | None]] = []

    async def fake_call_rpc(
        controller: str,
        params: Any = None,
        *,
        node: str | None = None,
        expect_response: bool = True,
        timeout: float | None = None,
    ) -> RPCResponse | None:
        calls.append((controller, params, timeout))
        ev_name, payload = responses[controller]
        return RPCResponse(controller=controller, req_id=1, event_name=ev_name, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    return calls


# ---------------------------------------------------------------------------
# Bool exclusion tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_bool", [True, False])
def test_two_factor_challenge_excludes_bool(bad_bool: bool) -> None:
    ch = TwoFactorChallenge.from_payload(
        {
            "purpose": "login",
            "token": "secret-tok",
            "stage": bad_bool,
            "expiresAt": bad_bool,
            "resendAt": bad_bool,
        }
    )
    assert ch.stage is None
    assert ch.expires_at_ms is None
    assert ch.resend_at_ms is None


def test_two_factor_challenge_accepts_numeric_values() -> None:
    ch = TwoFactorChallenge.from_payload(
        {
            "purpose": "login",
            "stage": 2,
            "expiresAt": 1700000000000.0,
            "resendAt": 1699999990000,
        }
    )
    assert ch.stage == 2
    assert ch.expires_at_ms == 1700000000000
    assert ch.resend_at_ms == 1699999990000


@pytest.mark.parametrize("bad_bool", [True, False])
def test_pending_post_2fa_excludes_bool(bad_bool: bool) -> None:
    pending = PendingPost2FAAuthorization(
        source="signin_2fa",
        _credentials={"sessionId": bad_bool, "ticketExpiresAt": bad_bool},
    )
    assert pending.session_id is None
    assert pending.ticket_expires_at_ms is None


def test_pending_post_2fa_accepts_ints() -> None:
    pending = PendingPost2FAAuthorization(
        source="signin_2fa",
        _credentials={"sessionId": 42, "ticketExpiresAt": 1700000000000},
    )
    assert pending.session_id == 42
    assert pending.ticket_expires_at_ms == 1700000000000


@pytest.mark.parametrize("bad_bool", [True, False])
def test_server_catalog_excludes_bool_coordinates_and_factors(tmp_path: Path, bad_bool: bool) -> None:
    fe_dir = tmp_path / "protocol" / "websocket"
    fe_dir.mkdir(parents=True)
    fe_topology = {
        "production": {
            "eu1": {
                "role": "game",
                "port": 443,
                "continent": "EU",
                "ll": [bad_bool, bad_bool],
                "distanceFactor": bad_bool,
                "cnDistanceFactor": bad_bool,
            }
        },
        "development": {},
    }
    (fe_dir / "fe_topology.json").write_text(json.dumps(fe_topology), encoding="utf-8")

    catalog = GameServerCatalog(protocol_root=tmp_path, environment="production")
    node = catalog.get("eu1")
    assert node is not None
    assert node.latitude is None
    assert node.longitude is None
    assert node.distance_factor == 1.0
    assert node.cn_distance_factor is None


def test_server_catalog_accepts_numeric_coordinates_and_factors(tmp_path: Path) -> None:
    fe_dir = tmp_path / "protocol" / "websocket"
    fe_dir.mkdir(parents=True)
    fe_topology = {
        "production": {
            "eu1": {
                "role": "game",
                "port": 443,
                "continent": "EU",
                "ll": [50.1, 8.6],
                "distanceFactor": 1.25,
                "cnDistanceFactor": 2.5,
            }
        },
        "development": {},
    }
    (fe_dir / "fe_topology.json").write_text(json.dumps(fe_topology), encoding="utf-8")

    catalog = GameServerCatalog(protocol_root=tmp_path, environment="production")
    node = catalog.get("eu1")
    assert node is not None
    assert node.latitude == 50.1
    assert node.longitude == 8.6
    assert node.distance_factor == 1.25
    assert node.cn_distance_factor == 2.5


@pytest.mark.asyncio
async def test_account_get_sessions_excludes_bool_session_id() -> None:
    client = MinesweeperClient()
    client.auth.state.apply_credentials({"session": "s", "ticket": "t", "sessionId": 100})
    client.auth.state.user_id = 77
    client.auth.state.username = "alice"
    _stub_rpc(
        client,
        {
            "GetSessionsWS": (
                "ApiEvent",
                {
                    "sessions": [
                        {"id": True, "device": "bad-true"},
                        {"sessionId": False, "device": "bad-false"},
                        {"id": 123, "device": "ok"},
                    ]
                },
            )
        },
    )
    sessions = await client.account.get_sessions()
    assert [s.session_id for s in sessions] == [None, None, 123]


# ---------------------------------------------------------------------------
# Marketplace JSON null fallback tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_marketplace_price_null_coercion() -> None:
    client = MinesweeperClient()
    _stub_rpc(
        client,
        {
            "GetMarketPriceWS": ("ApiEvent", {"itemType": None, "price": 50}),
            "GetEstPriceWS": ("ApiEvent", {"itemType": None, "coinClass": None, "price": 75}),
        },
    )
    mp = await client.marketplace.get_market_price("coin_gold")
    assert mp is not None
    assert mp.item_type == "coin_gold"
    assert mp.price == 50

    ep = await client.marketplace.get_estimated_price("coin_gold", coin_class="rare")
    assert ep is not None
    assert ep.item_type == "coin_gold"
    assert ep.coin_class == "rare"
    assert ep.price == 75


# ---------------------------------------------------------------------------
# Account Wave 2A methods
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_account_get_emc_data() -> None:
    client = MinesweeperClient()
    calls = _stub_rpc(client, {"GetEmcDataWS": ("ApiEvent", {"emc": 10, "rate": 2.5})})
    result = await client.account.get_emc_data(timeout=3.0)
    assert result == {"emc": 10, "rate": 2.5}
    assert calls == [("GetEmcDataWS", None, 3.0)]

    _stub_rpc(client, {"GetEmcDataWS": ("SkipEvent", None)})
    assert await client.account.get_emc_data() is None


@pytest.mark.asyncio
async def test_account_get_nft_happy_path_and_validation() -> None:
    client = MinesweeperClient()
    with pytest.raises(AuthorizationError):
        await client.account.get_nft()

    calls = _stub_rpc(client, {"GetNftWS": ("ApiEvent", {"tokens": []})})
    # Default is_update=False with explicit user_id
    res = await client.account.get_nft(12345, timeout=4.0)
    assert res == {"tokens": []}
    assert calls[-1] == ("GetNftWS", {"isUpdate": False, "userId": 12345}, 4.0)

    # Uses session user_id when omitted and allows explicit is_update=True
    client.auth.state.user_id = 99
    res2 = await client.account.get_nft(is_update=True)
    assert res2 == {"tokens": []}
    assert calls[-1] == ("GetNftWS", {"isUpdate": True, "userId": 99}, None)

    for bad_uid in (0, -5, True, False):
        with pytest.raises(ValidationError):
            await client.account.get_nft(bad_uid)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_account_get_recap_happy_path_and_validation() -> None:
    client = MinesweeperClient()
    with pytest.raises(AuthorizationError):
        await client.account.get_recap(2025)

    for bad_year in (0, -2025, True, False):
        with pytest.raises(ValidationError):
            await client.account.get_recap(bad_year, user_id=10)  # type: ignore[arg-type]

    for bad_uid in (0, -1, True, False):
        with pytest.raises(ValidationError):
            await client.account.get_recap(2025, user_id=bad_uid)  # type: ignore[arg-type]

    calls = _stub_rpc(client, {"GetRecapWS": ("ApiEvent", {"year": 2025, "games": 100})})
    res = await client.account.get_recap(2025, user_id=55, timeout=5.0)
    assert res == {"year": 2025, "games": 100}
    assert calls[-1] == ("GetRecapWS", {"userId": 55, "year": 2025}, 5.0)

    client.auth.state.user_id = 88
    res2 = await client.account.get_recap(2024)
    assert res2 == {"year": 2025, "games": 100}
    assert calls[-1] == ("GetRecapWS", {"userId": 88, "year": 2024}, None)


# ---------------------------------------------------------------------------
# Marketplace Wave 2A/2B methods
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_marketplace_get_best_offer_trade() -> None:
    client = MinesweeperClient()
    for bad_type in ("", "   "):
        with pytest.raises(ValidationError):
            await client.marketplace.get_best_offer_trade(bad_type, 10)
    for bad_price in (-1, -0.5, True, False, "10"):
        with pytest.raises(ValidationError):
            await client.marketplace.get_best_offer_trade("gem", bad_price)  # type: ignore[arg-type]

    calls = _stub_rpc(client, {"GetBestOfferTradeWS": ("ApiEvent", {"offerId": 7})})
    res = await client.marketplace.get_best_offer_trade("gem", 0, timeout=2.0)
    assert res == {"offerId": 7}
    assert calls == [("GetBestOfferTradeWS", {"itemType": "gem", "itemPrice": 0}, 2.0)]


@pytest.mark.asyncio
async def test_marketplace_get_new_trade_data() -> None:
    client = MinesweeperClient()
    calls = _stub_rpc(client, {"GetNewTradeDataWS": ("ApiEvent", {"categories": []})})
    res = await client.marketplace.get_new_trade_data()
    assert res == {"categories": []}
    assert calls[-1] == ("GetNewTradeDataWS", {"category": 0}, None)

    await client.marketplace.get_new_trade_data("skins", timeout=1.5)
    assert calls[-1] == ("GetNewTradeDataWS", {"category": "skins"}, 1.5)


@pytest.mark.asyncio
async def test_marketplace_get_new_exchange_data() -> None:
    client = MinesweeperClient()
    for bad_buyer in (0, -3, True, False):
        with pytest.raises(ValidationError):
            await client.marketplace.get_new_exchange_data(bad_buyer)  # type: ignore[arg-type]

    calls = _stub_rpc(client, {"GetNewExchangeDataWS": ("ApiEvent", {"buyer": {"id": 12}})})
    res = await client.marketplace.get_new_exchange_data(12, timeout=2.5)
    assert res == {"buyer": {"id": 12}}
    assert calls == [("GetNewExchangeDataWS", {"buyerId": 12}, 2.5)]


@pytest.mark.asyncio
async def test_marketplace_get_rates_graph_data() -> None:
    client = MinesweeperClient()
    for bad_date in (-1, True, False, 1.5):
        with pytest.raises(ValidationError):
            await client.marketplace.get_rates_graph_data(date_from=bad_date, item="coin", currency="USD")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        await client.marketplace.get_rates_graph_data(date_from=0, item="  ", currency="USD")
    for bad_currency in (True, False):
        with pytest.raises(ValidationError):
            await client.marketplace.get_rates_graph_data(date_from=0, item="coin", currency=bad_currency)

    calls = _stub_rpc(client, {"GetRatesGraphDataWS": ("ApiEvent", {"points": [[0, 1.0]]})})
    res = await client.marketplace.get_rates_graph_data(date_from=0, item="coin", currency="USD", timeout=3.0)
    assert res == {"points": [[0, 1.0]]}
    assert calls == [
        ("GetRatesGraphDataWS", {"dateFrom": 0, "item": "coin", "currency": "USD"}, 3.0)
    ]


@pytest.mark.asyncio
async def test_marketplace_get_worth_graph_data() -> None:
    client = MinesweeperClient()
    for bad_date in (-10, True, False, 2.0):
        with pytest.raises(ValidationError):
            await client.marketplace.get_worth_graph_data(date_from=bad_date, currency=1)  # type: ignore[arg-type]
    for bad_currency in (True, False):
        with pytest.raises(ValidationError):
            await client.marketplace.get_worth_graph_data(date_from=0, currency=bad_currency)
    for bad_uid in (0, -2, True, False):
        with pytest.raises(ValidationError):
            await client.marketplace.get_worth_graph_data(date_from=0, currency=1, user_id=bad_uid)  # type: ignore[arg-type]

    calls = _stub_rpc(client, {"GetWorthGraphDataWS": ("ApiEvent", {"points": [[1, 100]]})})
    res = await client.marketplace.get_worth_graph_data(date_from=0, currency="USD")
    assert res == {"points": [[1, 100]]}
    assert calls[-1] == ("GetWorthGraphDataWS", {"dateFrom": 0, "currency": "USD", "userId": 0}, None)

    client.auth.state.user_id = 66
    await client.marketplace.get_worth_graph_data(date_from=100, currency=2, timeout=4.0)
    assert calls[-1] == ("GetWorthGraphDataWS", {"dateFrom": 100, "currency": 2, "userId": 66}, 4.0)

    await client.marketplace.get_worth_graph_data(date_from=100, currency=2, user_id=77)
    assert calls[-1] == ("GetWorthGraphDataWS", {"dateFrom": 100, "currency": 2, "userId": 77}, None)


@pytest.mark.asyncio
async def test_marketplace_fetch_nft_table() -> None:
    client = MinesweeperClient()
    calls = _stub_rpc(
        client,
        {
            "FetchNftTableWS": (
                "ApiEvent",
                {"url": "/emc", "rows": [{"id": 1}], "initData": {"total": 1}, "count": 1, "position": 0},
            )
        },
    )
    page = await client.marketplace.fetch_nft_table(params={"sort": "price"}, limit=20, offset=5, timeout=3.5)
    assert isinstance(page, TablePage)
    assert page.url == "/emc"
    assert page.rows == [{"id": 1}]
    assert page.count == 1
    assert calls == [
        (
            "FetchNftTableWS",
            {"url": "/emc", "dataType": 3, "params": {"sort": "price"}, "limit": 20, "offset": 5},
            3.5,
        )
    ]

    with pytest.raises(ValidationError):
        await client.marketplace.fetch_nft_table(limit=0)
