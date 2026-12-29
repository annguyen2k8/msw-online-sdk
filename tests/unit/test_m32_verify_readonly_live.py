"""Offline unit tests for scripts/verify_readonly_live.py (M32)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from minesweeper_sdk.config import ClientConfig
from minesweeper_sdk.exceptions import SessionExpiredError
from minesweeper_sdk.models import ControllerMetadata, RPCResponse, SafetyClass
from minesweeper_sdk.rpc.registry import ControllerRegistry
from minesweeper_sdk.schemas.loader import SchemaLoader

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str, rel_path: str) -> ModuleType:
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


verify_mod = _load_script("verify_readonly_live", "scripts/verify_readonly_live.py")
validate_repo_mod = _load_script("validate_repo_ref", "scripts/validate_repo.py")
validate_runtime_mod = _load_script("validate_runtime_ref", "scripts/validate_runtime.py")


def _make_meta(controller: str, safety_class: SafetyClass) -> ControllerMetadata:
    return ControllerMetadata(
        controller=controller,
        role="main",
        category="test",
        communication_class="request-response",
        mapping_completeness="complete",
        runtime_status="static-only",
        confidence="high",
        request_kind="null",
        nullable_request=True,
        safety_class=safety_class,
        is_safe_public=safety_class == SafetyClass.PUBLIC_READ_ONLY,
    )


def test_assert_safe_to_probe_blocks_blocklist_and_unsafe_classes() -> None:
    expected_blocked = {
        "CheckArenaFinishedWS",
        "CheckEventCompensationWS",
        "CheckPvpSeasonRewardWS",
        "CheckSeasonRewardWS",
        "CheckChampRewardWS",
        "SignInWS",
        "User2faWS",
    }
    assert expected_blocked.issubset(verify_mod.BLOCKED_CONTROLLERS)

    for ctrl in expected_blocked:
        meta = _make_meta(ctrl, SafetyClass.PUBLIC_READ_ONLY)
        with pytest.raises(ValueError, match="blocklist"):
            verify_mod.assert_safe_to_probe(ctrl, meta)

    for disallowed in (
        SafetyClass.STATE_CHANGING,
        SafetyClass.SENSITIVE,
        SafetyClass.ADMINISTRATIVE,
        SafetyClass.UNKNOWN,
    ):
        meta = _make_meta("SafeLookingNameWS", disallowed)
        with pytest.raises(ValueError, match="disallowed safety_class"):
            verify_mod.assert_safe_to_probe("SafeLookingNameWS", meta)

    # Allowed safety classes pass when not blocklisted
    verify_mod.assert_safe_to_probe("GetPlayersOnlineCountWS", _make_meta("GetPlayersOnlineCountWS", SafetyClass.PUBLIC_READ_ONLY))
    verify_mod.assert_safe_to_probe("GetWalletDataWS", _make_meta("GetWalletDataWS", SafetyClass.SESSION_SCOPED))


def test_probe_catalog_contains_no_blocked_controllers_and_matches_registry() -> None:
    registry = ControllerRegistry(SchemaLoader(ClientConfig().protocol_root).load_controllers())
    catalog = verify_mod.build_probe_catalog()
    names = [spec.controller for spec in catalog]
    assert len(names) == len(set(names)), "Duplicate controllers in probe catalog"
    assert not (set(names) & verify_mod.BLOCKED_CONTROLLERS)

    for spec in catalog:
        if spec.optional and not registry.has(spec.controller):
            continue
        meta = registry.get(spec.controller)
        verify_mod.assert_safe_to_probe(spec.controller, meta)


def test_fixed_request_builders_match_js_g174_and_caller_schemas() -> None:
    catalog = {spec.controller: spec for spec in verify_mod.build_probe_catalog()}
    samples = verify_mod.SampleIds(
        champ_id=24322,
        trade_id=555,
        exchange_id=666,
        arena_id=777,
        game_id=6861138178,
        user_id=5071,
        operator_user_id=12345,
    )
    date_from = 1764000000000
    recap_year = 2024

    def _build(name: str) -> Any:
        return catalog[name].params_factory(samples, date_from, recap_year)

    assert _build("GetNewTradeDataWS") == {"category": 1}
    assert _build("GetRecapWS") == {"userId": 5071, "year": 2024}
    assert _build("GetRatesGraphDataWS") == {"dateFrom": date_from, "item": "M", "currency": "USD"}
    assert _build("GetWorthGraphDataWS") == {"dateFrom": date_from, "currency": "USD", "userId": 5071}
    assert _build("GetGameSeriesWS") == {"gameId": 6861138178, "category": "mastery"}
    assert _build("GetAllTalentsWS") == {"page": 1}
    assert _build("GetGuessesWS") == {"gameId": 6861138178}
    assert _build("GetWinChanceWS") == {"gameId": 6861138178}

    expected_tables: dict[str, tuple[str, dict[str, Any]]] = {
        "FetchTradeTableWS": (
            "/marketplace",
            {
                "userId": 12345,
                "sortBy": "itemPrice",
                "type": 1,
                "isMySales": False,
                "cat1": 0,
                "cat2": 0,
                "cat3": 0,
                "eqQuality": 0,
                "eqGem": 0,
            },
        ),
        "FetchExchangeTableWS": ("/exchanges", {"userId": 12345, "type": 1}),
        "FetchArenaTableWS": ("/arenas", {"userId": None, "level": 0, "type": 0}),
        "FetchUserWorthTableWS": ("/economy", {"userId": 12345}),
        "FetchUserResultMyTableWS": (
            "/my-games",
            {
                "userId": 12345,
                "level": 1,
                "sizeX": 9,
                "sizeY": 9,
                "mines": 10,
                "nfOnly": False,
                "sortBy": "duration",
                "season": 0,
                "isAllSizes": False,
                "isAllGames": False,
                "isNoReplays": False,
            },
        ),
        "FetchUserResultNewsTableWS": ("/news", {"userId": None, "season": 0, "sortBy": "", "reward": None}),
        "FetchLevelStatTableWS": ("/statistics", {"userId": None, "season": 0, "sortBy": "timeAll"}),
        "FetchNftTableWS": ("/emc", {"userId": 12345}),
        "FetchChatMessageTableWS": ("/chat-history", {"userId": None, "channelId": None, "template": ""}),
        "FetchChampBestResultTableWS": ("/championship", {"userId": 12345, "champId": 24322}),
        "FetchPlayersOnlineTableWS": ("/players-online", {"userId": 12345}),
        "FetchBestResultTableWS": (
            "/ranking",
            {
                "userId": 12345,
                "level": 1,
                "sizeX": 9,
                "sizeY": 9,
                "mines": 10,
                "nfOnly": False,
                "sortBy": "duration",
                "season": 0,
            },
        ),
        "FetchUserStatTableWS": (
            "/best-players",
            {"userId": 12345, "season": 0, "country": None, "sortBy": "score", "brLevel": None},
        ),
        "FetchQuestTableWS": ("/quests/5071", {"userId": 5071}),
        "FetchArenaBestResultTableWS": (
            "/best-players/arena",
            {"userId": 12345, "season": 0, "country": None, "arenaType": 0, "arenaLevel": 0},
        ),
    }
    for ctrl, (exp_url, exp_params) in expected_tables.items():
        built = _build(ctrl)
        assert built == {
            "url": exp_url,
            "dataType": 3,
            "limit": 5,
            "offset": 0,
            "params": exp_params,
        }, f"Mismatch for {ctrl}: {built}"

    # Verify ordering: discovery probes precede sample-dependent probes.
    order = [spec.controller for spec in verify_mod.build_probe_catalog()]
    assert order.index("GetAllChampsWS") < order.index("FetchChampBestResultTableWS")
    assert order.index("GetAllChampsWS") < order.index("GetChampLobbiesWS")
    assert order.index("GetAllChampsWS") < order.index("GetHauntedBoardsWS")
    assert order.index("GetAllChampsWS") < order.index("GetGameSeriesWS")
    assert order.index("FetchBestResultTableWS") < order.index("GetGameSeriesWS")
    assert order.index("FetchBestResultTableWS") < order.index("GetGuessesWS")
    assert order.index("FetchBestResultTableWS") < order.index("GetWinChanceWS")
    assert order.index("SearchUserWS") < order.index("FetchQuestTableWS")


def test_update_sample_ids_extracts_champ_game_trade_exchange_arena_ids() -> None:
    samples = verify_mod.SampleIds()
    verify_mod._update_sample_ids(
        "GetAllChampsWS",
        {
            "allChamps": [
                {
                    "season": 24322,
                    "myPos": 41958,
                    "myStat": {
                        "champId": 24322,
                        "game1Id": 6861138178,
                        "arenaId": None,
                        "id": 44243714,
                    },
                    "stat": [{"arenaId": 99911}],
                }
            ]
        },
        samples,
    )
    assert samples.champ_id == 24322
    assert samples.game_id == 6861138178
    assert samples.arena_id == 99911

    samples2 = verify_mod.SampleIds()
    verify_mod._update_sample_ids("FetchTradeTableWS", {"url": "/marketplace", "rows": [{"id": 101}]}, samples2)
    verify_mod._update_sample_ids("FetchExchangeTableWS", {"url": "/exchanges", "rows": [{"id": 202}]}, samples2)
    verify_mod._update_sample_ids("FetchArenaTableWS", {"url": "/arenas", "rows": [{"id": 303}]}, samples2)
    verify_mod._update_sample_ids("FetchBestResultTableWS", {"url": "/ranking", "rows": [{"gameId": 404}]}, samples2)
    assert samples2.trade_id == 101
    assert samples2.exchange_id == 202
    assert samples2.arena_id == 303
    assert samples2.game_id == 404

    # Fallback when myStat is null: extract champId from season and gameId from stat[*]
    samples3 = verify_mod.SampleIds()
    verify_mod._update_sample_ids(
        "GetAllChampsWS",
        {"allChamps": [{"season": 24321, "myStat": None, "stat": [{"game2Id": 777001}]}]},
        samples3,
    )
    assert samples3.champ_id == 24321
    assert samples3.game_id == 777001


def test_redact_capture_payload_eliminates_all_validator_sensitive_patterns() -> None:
    raw_payload: dict[str, Any] = {
        "userId": 123456,
        "sessionId": 987654,
        "ticket": "supersecret_ticket_1234567890",
        "session": "abcdef0123456789sessionvalue",
        "cookie": "connect.sid=s%3Aabc.def_ghi-123",
        "rawHeader": "Cookie: connect.sid=s%3Axyz.987_654",
        "email": "operator@example.com",
        "ip": "203.0.113.42",
        "clientIp": "198.51.100.7",
        "deviceId": "dev-12345",
        "username": "secret_operator",
        "phone": "+15551234567",
        "password": "hunter2-password",
        "authToken": "tok_abcdef123456",
        "nested": [
            {
                "userId": 654321,
                "sessionId": "12345678901234",
                "secret": "top-secret",
                "count": 42,
                "equipment": [{"quality": 3}],
            }
        ],
    }

    redacted = verify_mod.redact_capture_payload(raw_payload)
    assert redacted["userId"] == "<REDACTED>"
    assert redacted["sessionId"] == "<REDACTED>"
    assert redacted["ticket"] == "<REDACTED>"
    assert redacted["session"] == "<REDACTED>"
    assert redacted["cookie"] == "<REDACTED>"
    assert redacted["rawHeader"] == "<REDACTED>"
    assert redacted["email"] == "<REDACTED>"
    assert redacted["ip"] == "<REDACTED>"
    assert redacted["clientIp"] == "<REDACTED>"
    assert redacted["deviceId"] == "<REDACTED>"
    assert redacted["username"] == "<REDACTED>"
    assert redacted["phone"] == "<REDACTED>"
    assert redacted["password"] == "<REDACTED>"
    assert redacted["authToken"] == "<REDACTED>"
    assert redacted["nested"][0]["userId"] == "<REDACTED>"
    assert redacted["nested"][0]["sessionId"] == "<REDACTED>"
    assert redacted["nested"][0]["secret"] == "<REDACTED>"
    assert redacted["nested"][0]["count"] == 42
    assert redacted["nested"][0]["equipment"] == [{"quality": 3}]

    serialized = json.dumps(redacted)
    for pat in (*validate_repo_mod.SENSITIVE_PATTERNS, *validate_runtime_mod.SENSITIVE_PATTERNS):
        assert pat.search(serialized) is None, f"Pattern still matched redacted payload: {pat.pattern}"


def test_compact_payload_truncates_lists_and_dicts_deterministically() -> None:
    large = {
        f"k{i:02d}": [j for j in range(10)]
        for i in range(20)
    }
    compacted_a = verify_mod.compact_payload(large, max_list_items=3, max_dict_keys=15, max_depth=4)
    compacted_b = verify_mod.compact_payload(large, max_list_items=3, max_dict_keys=15, max_depth=4)
    assert compacted_a == compacted_b
    assert compacted_a["_truncated_total_keys"] == 20
    assert len([k for k in compacted_a if k != "_truncated_total_keys"]) == 15
    assert compacted_a["k00"] == [0, 1, 2, {"_truncated_total_len": 10}]

    deep = {"a": {"b": {"c": {"d": {"e": 1}}}}}
    compacted_deep = verify_mod.compact_payload(deep, max_depth=3)
    assert compacted_deep["a"]["b"]["c"] == {"_truncated_depth": True, "_key_count": 1}


class _FakeClient:
    def __init__(
        self,
        call_events: list[tuple[str, Any]],
        *,
        version: int = 1089,
        extra_controllers: dict[str, ControllerMetadata] | None = None,
        fail_connect_roles: set[str] | None = None,
        operator_user_id: int | None = None,
    ) -> None:
        self.call_events = call_events
        self.active_client_version = 1064
        self._target_version = version
        self.rpc = SimpleNamespace(client_version=1064)
        self.roles = SimpleNamespace(get_connection=lambda role: SimpleNamespace(node="main5"))
        self.auth = SimpleNamespace(state=SimpleNamespace(user_id=operator_user_id))
        self.closed = False
        self.recorded_calls: list[tuple[str, Any]] = []
        self._fail_connect_roles = fail_connect_roles or set()
        loaded = dict(SchemaLoader(ClientConfig().protocol_root).load_controllers())
        if extra_controllers:
            loaded.update(extra_controllers)
        self._registry = ControllerRegistry(loaded)
        self.controllers = self._registry

    async def refresh_client_version(self) -> int:
        self.call_events.append(("refresh_client_version", None))
        self.active_client_version = self._target_version
        self.rpc.client_version = self._target_version
        return self._target_version

    async def authorize(self) -> None:
        self.call_events.append(("authorize", None))
        await self.refresh_client_version()

    async def connect_role(self, role: str = "main") -> None:
        self.call_events.append(("connect_role", role))
        if role in self._fail_connect_roles:
            raise RuntimeError(f"role {role} unavailable")

    def get_controller(self, controller: str) -> ControllerMetadata:
        return self._registry.get(controller)

    async def call_rpc(self, controller: str, params: Any = None, *, timeout: float | None = None) -> RPCResponse:
        self.recorded_calls.append((controller, params))
        if controller == "SearchUserWS":
            return RPCResponse(
                controller=controller,
                req_id=1,
                event_name="ApiEvent",
                payload={"result": [{"id": 77777, "username": "alex_public", "country": "US"}]},
            )
        if controller == "FetchTradeTableWS":
            return RPCResponse(
                controller=controller,
                req_id=2,
                event_name="ApiEvent",
                payload={"data": [{"id": 555, "userId": 999999, "sessionId": 111222}]},
            )
        if controller == "GetTradeDetailDataWS":
            return RPCResponse(
                controller=controller,
                req_id=3,
                event_name="ApiEvent",
                payload={"trade": {"id": 555, "seller": {"userId": 888888}}, "ticket": "secret_ticket_value_99"},
            )
        if controller == "GetNftWS":
            return RPCResponse(
                controller=controller,
                req_id=4,
                event_name="ApiEvent",
                payload={"userId": 77777, "tokens": []},
            )
        if controller == "GetAllChampsWS":
            return RPCResponse(
                controller=controller,
                req_id=6,
                event_name="ApiEvent",
                payload={
                    "allChamps": [
                        {
                            "season": 24322,
                            "myStat": {"champId": 24322, "game1Id": 6861138178, "arenaId": None},
                            "stat": [],
                        }
                    ]
                },
            )
        if controller == "FetchExchangeTableWS":
            return RPCResponse(
                controller=controller,
                req_id=7,
                event_name="ApiEvent",
                payload={"url": "/exchanges", "rows": [{"id": 666}]},
            )
        if controller == "FetchArenaTableWS":
            return RPCResponse(
                controller=controller,
                req_id=8,
                event_name="ApiEvent",
                payload={"url": "/arenas", "rows": [{"id": 777}]},
            )
        return RPCResponse(
            controller=controller,
            req_id=5,
            event_name="ApiEvent",
            payload={"ok": True, "session": "session_secret_value_123"},
        )

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_run_verification_refreshes_version_before_connect_and_enforces_safe_params(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    session_file = tmp_path / "session.json"
    original_content = '{"cookie":"connect.sid=s%3Afake.session"}\n'
    session_file.write_text(original_content, encoding="utf-8")

    events: list[tuple[str, Any]] = []
    created_client = _FakeClient(events, version=1089)

    async def _fake_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        events.append(("from_session_file", Path(path)))
        assert config is not None
        assert config.allow_state_changing is False
        assert config.allow_unsafe_controllers is False
        return created_client

    monkeypatch.setattr(verify_mod.MinesweeperClient, "from_session_file", _fake_from_session_file)

    probes = [
        spec
        for spec in verify_mod.build_probe_catalog()
        if spec.controller in {"SearchUserWS", "FetchTradeTableWS", "GetTradeDetailDataWS", "GetNftWS", "GetWalletDataWS"}
    ]
    report = await verify_mod.run_verification(
        session_file=session_file,
        spacing=0.25,
        timeout=5.0,
        probes=probes,
    )

    assert events[0][0] == "from_session_file"
    assert events[1][0] == "refresh_client_version"
    assert events[2] == ("connect_role", "main")
    assert created_client.closed is True
    assert session_file.read_text(encoding="utf-8") == original_content

    assert report["auth_mode"] == "authenticated"
    assert report["session_status"] == "active"
    assert report["active_client_version"] == 1089
    assert report["node"] == "main5"

    calls_by_ctrl = dict(created_client.recorded_calls)
    assert calls_by_ctrl["GetTradeDetailDataWS"] == {"tradeId": 555, "tradeDetailVisit": False}
    assert calls_by_ctrl["GetNftWS"] == {"isUpdate": False, "userId": 77777}
    assert "GetWalletDataWS" in calls_by_ctrl

    for ctrl in ("SearchUserWS", "FetchTradeTableWS", "GetTradeDetailDataWS", "GetNftWS", "GetWalletDataWS"):
        entry = report["results"][ctrl]
        assert entry["status"] == "runtime-response-verified"
        assert entry["response_event"] == "ApiEvent"

    serialized = json.dumps(report)
    assert "alex_public" not in serialized
    assert "secret_ticket_value_99" not in serialized
    assert "session_secret_value_123" not in serialized
    assert "999999" not in serialized
    assert "888888" not in serialized
    for pat in (*validate_repo_mod.SENSITIVE_PATTERNS, *validate_runtime_mod.SENSITIVE_PATTERNS):
        assert pat.search(serialized) is None, f"Pattern matched report: {pat.pattern}"


@pytest.mark.asyncio
async def test_run_verification_falls_back_to_guest_on_session_expired(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    session_file = tmp_path / "expired_session.json"
    original_content = '{"cookie":"connect.sid=s%3Aexpired.token"}\n'
    session_file.write_text(original_content, encoding="utf-8")

    events: list[tuple[str, Any]] = []
    guest_client = _FakeClient(events, version=1089)

    async def _expired_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        events.append(("from_session_file", Path(path)))
        raise SessionExpiredError("expired")

    def _client_factory(cfg: ClientConfig) -> _FakeClient:
        assert cfg.allow_state_changing is False
        assert cfg.allow_unsafe_controllers is False
        return guest_client

    _client_factory.from_session_file = _expired_from_session_file  # type: ignore[attr-defined]
    monkeypatch.setattr(verify_mod, "MinesweeperClient", _client_factory)

    probes = [
        spec
        for spec in verify_mod.build_probe_catalog()
        if spec.controller in {"GetPlayersOnlineCountWS", "GetWalletDataWS"}
    ]
    report = await verify_mod.run_verification(
        session_file=session_file,
        spacing=0.25,
        probes=probes,
    )

    assert report["auth_mode"] == "guest_fallback"
    assert report["session_status"] == "expired"
    assert report["results"]["GetPlayersOnlineCountWS"]["status"] == "runtime-response-verified"
    assert report["results"]["GetWalletDataWS"]["status"] == "skipped_requires_auth"
    assert session_file.read_text(encoding="utf-8") == original_content
    assert events == [
        ("from_session_file", session_file),
        ("authorize", None),
        ("refresh_client_version", None),
        ("connect_role", "main"),
    ]


@pytest.mark.asyncio
async def test_optional_build_1089_probes_skip_when_absent_and_run_when_present(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    session_file = tmp_path / "session.json"
    session_file.write_text('{"cookie":"connect.sid=s%3Afake.session"}\n', encoding="utf-8")

    # 1. Absent from registry -> skipped_not_in_registry cleanly
    events_absent: list[tuple[str, Any]] = []
    client_absent = _FakeClient(events_absent, version=1089)
    # Remove any build-1089 controllers if synced into bundled catalog
    for name in ("GetAllTalentsWS", "GetGuessesWS", "GetWinChanceWS"):
        client_absent._registry._controllers.pop(name, None)

    async def _absent_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        return client_absent

    monkeypatch.setattr(verify_mod.MinesweeperClient, "from_session_file", _absent_from_session_file)
    target_names = {
        "GetAllChampsWS",
        "GetAllTalentsWS",
        "GetGuessesWS",
        "GetWinChanceWS",
        "GetGameSeriesWS",
    }
    probes = [spec for spec in verify_mod.build_probe_catalog() if spec.controller in target_names]
    report_absent = await verify_mod.run_verification(session_file=session_file, spacing=0.25, probes=probes)
    for name in ("GetAllTalentsWS", "GetGuessesWS", "GetWinChanceWS"):
        assert report_absent["results"][name]["status"] == "skipped_not_in_registry"
    assert report_absent["results"]["GetGameSeriesWS"]["status"] == "runtime-response-verified"

    # 2. Present in registry and hint role connects -> all run and verify
    def _meta_with_role(ctrl: str, role: str) -> ControllerMetadata:
        return ControllerMetadata(
            controller=ctrl,
            role=role,
            category="test",
            communication_class="request-response",
            mapping_completeness="complete",
            runtime_status="static-only",
            confidence="high",
            request_kind="object",
            nullable_request=False,
            safety_class=SafetyClass.PUBLIC_READ_ONLY,
            is_safe_public=True,
        )

    extras = {
        "GetAllTalentsWS": _meta_with_role("GetAllTalentsWS", "main"),
        "GetGuessesWS": _meta_with_role("GetGuessesWS", "hint"),
        "GetWinChanceWS": _meta_with_role("GetWinChanceWS", "hint"),
    }
    events_present: list[tuple[str, Any]] = []
    client_present = _FakeClient(events_present, version=1089, extra_controllers=extras)

    async def _present_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        return client_present

    monkeypatch.setattr(verify_mod.MinesweeperClient, "from_session_file", _present_from_session_file)
    report_present = await verify_mod.run_verification(session_file=session_file, spacing=0.25, probes=probes)
    assert ("connect_role", "hint") in events_present
    calls = dict(client_present.recorded_calls)
    assert calls["GetAllTalentsWS"] == {"page": 1}
    assert calls["GetGuessesWS"] == {"gameId": 6861138178}
    assert calls["GetWinChanceWS"] == {"gameId": 6861138178}
    assert calls["GetGameSeriesWS"] == {"gameId": 6861138178, "category": "mastery"}
    for name in ("GetAllTalentsWS", "GetGuessesWS", "GetWinChanceWS", "GetGameSeriesWS"):
        assert report_present["results"][name]["status"] == "runtime-response-verified"

    # 3. Hint role fails to connect -> skipped_role_unavailable without aborting
    events_fail_hint: list[tuple[str, Any]] = []
    client_fail_hint = _FakeClient(
        events_fail_hint,
        version=1089,
        extra_controllers=extras,
        fail_connect_roles={"hint"},
    )

    async def _fail_hint_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        return client_fail_hint

    monkeypatch.setattr(verify_mod.MinesweeperClient, "from_session_file", _fail_hint_from_session_file)
    report_fail_hint = await verify_mod.run_verification(session_file=session_file, spacing=0.25, probes=probes)
    assert report_fail_hint["results"]["GetAllTalentsWS"]["status"] == "runtime-response-verified"
    assert report_fail_hint["results"]["GetGameSeriesWS"]["status"] == "runtime-response-verified"
    assert report_fail_hint["results"]["GetGuessesWS"]["status"] == "skipped_role_unavailable"
    assert report_fail_hint["results"]["GetWinChanceWS"]["status"] == "skipped_role_unavailable"
    assert events_fail_hint.count(("connect_role", "hint")) == 1


@pytest.mark.asyncio
async def test_run_verification_no_guest_fallback_raises(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    session_file = tmp_path / "expired_session.json"
    session_file.write_text("{}\n", encoding="utf-8")

    async def _expired_from_session_file(path: Path, *, config: ClientConfig | None = None) -> _FakeClient:
        raise SessionExpiredError("expired")

    monkeypatch.setattr(verify_mod.MinesweeperClient, "from_session_file", _expired_from_session_file)

    with pytest.raises(SessionExpiredError):
        await verify_mod.run_verification(
            session_file=session_file,
            no_guest_fallback=True,
            spacing=0.25,
            probes=[],
        )


def test_update_protocol_files_updates_both_locations_and_summaries(tmp_path: Path) -> None:
    ctrl_dir = tmp_path / "protocol" / "controllers"
    bundled_dir = tmp_path / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol" / "controllers"
    schema_cov_path = tmp_path / "protocol" / "analysis" / "SCHEMA_COVERAGE.json"
    inv_path = tmp_path / "discovery" / "inventory.json"
    ctrl_dir.mkdir(parents=True)
    bundled_dir.mkdir(parents=True)
    schema_cov_path.parent.mkdir(parents=True)
    inv_path.parent.mkdir(parents=True)

    sample_ctrl = {
        "controller": "GetRanksTableWS",
        "role": "main",
        "runtime_verification": {"status": "static-only"},
    }
    other_ctrl = {
        "controller": "GetHofTableWS",
        "role": "main",
        "runtime_verification": {"status": "static-only"},
    }
    for d in (ctrl_dir, bundled_dir):
        (d / "GetRanksTableWS.json").write_text(json.dumps(sample_ctrl), encoding="utf-8")
        (d / "GetHofTableWS.json").write_text(json.dumps(other_ctrl), encoding="utf-8")

    schema_cov_path.write_text(json.dumps({"runtime_verification": {"static-only": 2}}), encoding="utf-8")
    inv_path.write_text(
        json.dumps({"protocol_catalog": {"combined_runtime_verification": {"static-only": 2}}}),
        encoding="utf-8",
    )

    report = {
        "verified_at": "2026-12-29T08:00:00Z",
        "results": {
            "GetRanksTableWS": {
                "status": "runtime-response-verified",
                "response_event": "ApiEvent",
                "payload_type": "dict",
            },
            "GetHofTableWS": {
                "status": "skip_event",
                "response_event": "SkipEvent",
                "payload_type": "null",
            },
        },
    }

    updated = verify_mod.update_protocol_files(report, repo_root=tmp_path)
    assert updated == ["GetRanksTableWS"]

    expected_rv = {
        "status": "runtime-response-verified",
        "verified_at": "2026-12-29T08:00:00Z",
        "source": "evidence/LIVE_VERIFIED/readonly_verification_redacted.json",
        "response_event": "ApiEvent",
        "payload_type": "dict",
    }
    for d in (ctrl_dir, bundled_dir):
        ranks_data = json.loads((d / "GetRanksTableWS.json").read_text(encoding="utf-8"))
        assert ranks_data["role"] == "main"
        assert ranks_data["runtime_verification"] == expected_rv
        hof_data = json.loads((d / "GetHofTableWS.json").read_text(encoding="utf-8"))
        assert hof_data["runtime_verification"] == {"status": "static-only"}

    cov = json.loads(schema_cov_path.read_text(encoding="utf-8"))
    assert cov["runtime_verification"] == {"runtime-response-verified": 1, "static-only": 1}
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    assert inv["protocol_catalog"]["combined_runtime_verification"] == {
        "runtime-response-verified": 1,
        "static-only": 1,
    }
