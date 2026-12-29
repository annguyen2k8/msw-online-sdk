#!/usr/bin/env python3
"""Strictly read-only, opt-in live verification and redaction script for minesweeper.online."""

import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from minesweeper_sdk.client import MinesweeperClient  # noqa: E402
from minesweeper_sdk.config import ClientConfig  # noqa: E402
from minesweeper_sdk.evidence_pipeline import REDACTED_VALUE, redact_sensitive_data  # noqa: E402
from minesweeper_sdk.exceptions import (  # noqa: E402
    RPCResponseError,
    RPCTimeoutError,
    ServerRPCError,
    SessionExpiredError,
    UnknownControllerError,
)
from minesweeper_sdk.models import ControllerMetadata, SafetyClass  # noqa: E402

DEFAULT_OUTPUT_REL = "evidence/LIVE_VERIFIED/readonly_verification_redacted.json"
DEFAULT_TIMEOUT = 8.0
DEFAULT_SPACING = 0.35
MIN_SPACING = 0.25
DEFAULT_RECAP_YEAR = 2024

ALLOWED_SAFETY_CLASSES: frozenset[SafetyClass] = frozenset(
    {
        SafetyClass.PUBLIC_READ_ONLY,
        SafetyClass.SESSION_SCOPED,
    }
)

# Hard-coded blocklist for controllers with potential side effects, reward claims,
# or sensitive auth flows. Refused regardless of SafetyClass metadata.
BLOCKED_CONTROLLERS: frozenset[str] = frozenset(
    {
        "CheckArenaFinishedWS",
        "CheckEventCompensationWS",
        "CheckPvpSeasonRewardWS",
        "CheckSeasonRewardWS",
        "CheckChampRewardWS",
        "SignInWS",
        "User2faWS",
    }
)

# Case-insensitive key substrings whose values must always be replaced with REDACTED_VALUE.
_REDACT_KEY_SUBSTRINGS: tuple[str, ...] = (
    "userid",
    "sessionid",
    "session",
    "ticket",
    "token",
    "cookie",
    "email",
    "device",
    "username",
    "phone",
    "password",
    "secret",
    "auth",
    "connect.sid",
)

_IP_KEY_SUBSTRINGS: tuple[str, ...] = (
    "ipaddr",
    "ipaddress",
    "clientip",
    "userip",
    "remoteip",
    "sourceip",
    "peerip",
    "hostip",
    "ipv4",
    "ipv6",
)

_CONNECT_SID_VALUE_RE = re.compile(r"connect\.sid=s%3A[A-Za-z0-9._-]+")
_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|[^a-zA-Z0-9]+")


@dataclass(slots=True)
class SampleIds:
    """Public sample identifiers discovered during early read-only probes."""

    champ_id: int | None = None
    trade_id: int | None = None
    exchange_id: int | None = None
    arena_id: int | None = None
    game_id: int | None = None
    user_id: int | None = None
    operator_user_id: int | None = None


@dataclass(frozen=True, slots=True)
class ProbeSpec:
    """Declarative specification for a single read-only RPC probe."""

    controller: str
    params_factory: Callable[[SampleIds, int, int], Any]
    requires_auth: bool = False
    required_sample: str | None = None
    optional: bool = False


def assert_safe_to_probe(controller: str, meta: ControllerMetadata) -> None:
    """Raise ValueError if a controller is blocklisted or outside allowed safety classes."""
    if controller in BLOCKED_CONTROLLERS or meta.controller in BLOCKED_CONTROLLERS:
        raise ValueError(f"Controller '{controller}' is in the hard-coded safety blocklist")
    if meta.safety_class not in ALLOWED_SAFETY_CLASSES:
        raise ValueError(
            f"Controller '{controller}' has disallowed safety_class={meta.safety_class.value!r}"
        )


def _is_redact_key(key: str) -> bool:
    key_lower = key.lower()
    if any(sub in key_lower for sub in _REDACT_KEY_SUBSTRINGS):
        return True
    key_norm = re.sub(r"[^a-z0-9]+", "", key_lower)
    if key_norm == "ip" or any(sub in key_norm for sub in _IP_KEY_SUBSTRINGS):
        return True
    tokens = [tok.lower() for tok in _CAMEL_BOUNDARY_RE.split(key) if tok]
    return "ip" in tokens


def _redact_recursive(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for raw_key, raw_val in value.items():
            key_str = str(raw_key)
            if _is_redact_key(key_str):
                out[key_str] = REDACTED_VALUE
            else:
                out[key_str] = _redact_recursive(raw_val)
        return out
    if isinstance(value, list):
        return [_redact_recursive(item) for item in value]
    if isinstance(value, tuple):
        return [_redact_recursive(item) for item in value]
    if isinstance(value, str) and ("connect.sid=s%3A" in value or _CONNECT_SID_VALUE_RE.search(value)):
        return REDACTED_VALUE
    return value


def redact_capture_payload(payload: Any) -> Any:
    """Strictly redact sensitive keys (including numeric IDs) and session cookie values."""
    redacted, _summary = redact_sensitive_data(payload, redact_value_patterns=True)
    return _redact_recursive(redacted)


def _compact_with_depth(
    value: Any,
    *,
    max_list_items: int,
    max_dict_keys: int,
    max_depth: int,
    depth: int,
) -> Any:
    if depth >= max_depth:
        if isinstance(value, dict):
            return {"_truncated_depth": True, "_key_count": len(value)} if value else {}
        if isinstance(value, (list, tuple)):
            return [{"_truncated_depth": True, "_truncated_total_len": len(value)}] if value else []
        if isinstance(value, str) and value != REDACTED_VALUE and len(value) > 200:
            return f"{value[:200]}...<truncated>"
        return value

    if isinstance(value, dict):
        sorted_keys = sorted(value.keys(), key=str)
        out: dict[str, Any] = {}
        for key in sorted_keys[:max_dict_keys]:
            out[str(key)] = _compact_with_depth(
                value[key],
                max_list_items=max_list_items,
                max_dict_keys=max_dict_keys,
                max_depth=max_depth,
                depth=depth + 1,
            )
        if len(sorted_keys) > max_dict_keys:
            out["_truncated_total_keys"] = len(sorted_keys)
        return out

    if isinstance(value, (list, tuple)):
        items = [
            _compact_with_depth(
                item,
                max_list_items=max_list_items,
                max_dict_keys=max_dict_keys,
                max_depth=max_depth,
                depth=depth + 1,
            )
            for item in value[:max_list_items]
        ]
        if len(value) > max_list_items:
            items.append({"_truncated_total_len": len(value)})
        return items

    if isinstance(value, str) and value != REDACTED_VALUE and len(value) > 500:
        return f"{value[:500]}...<truncated>"

    return value


def compact_payload(
    value: Any,
    *,
    max_list_items: int = 3,
    max_dict_keys: int = 15,
    max_depth: int = 4,
) -> Any:
    """Deterministically truncate large lists, dicts, and deep nests for evidence previews."""
    return _compact_with_depth(
        value,
        max_list_items=max_list_items,
        max_dict_keys=max_dict_keys,
        max_depth=max_depth,
        depth=0,
    )


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    return type(value).__name__


def _build_schema_contract_summary(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        return {
            "payload_type": "dict",
            "top_level_keys": sorted(str(k) for k in payload),
            "field_types": {str(k): _json_type_name(v) for k, v in sorted(payload.items(), key=lambda kv: str(kv[0]))},
        }
    return {
        "payload_type": _json_type_name(payload),
        "top_level_keys": [],
        "field_types": {},
    }


def _to_positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str) and value.isdigit():
        parsed = int(value)
        return parsed if parsed > 0 else None
    return None


def _extract_id_from_rows(
    payload: Any,
    *,
    direct_keys: tuple[str, ...] = (),
    list_keys: tuple[str, ...] = ("items", "rows", "data", "result"),
    row_id_keys: tuple[str, ...] = ("id",),
) -> int | None:
    if not isinstance(payload, dict):
        return None
    for key in direct_keys:
        found = _to_positive_int(payload.get(key))
        if found is not None:
            return found
    for list_key in list_keys:
        rows = payload.get(list_key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for id_key in row_id_keys:
                found = _to_positive_int(row.get(id_key))
                if found is not None:
                    return found
    return None


def _extract_from_champ_rows(
    payload: dict[str, Any],
    *,
    samples: SampleIds,
) -> None:
    """Extract champ_id, game_id, and arena_id from GetAllChampsWS payloads.

    Real rows in ``allChamps`` carry ``season`` (the championship ID), ``myStat``
    (with ``champId``, ``game1Id``..``game4Id``, ``arenaId``), and ``stat`` rows.
    """
    if samples.champ_id is None:
        samples.champ_id = _to_positive_int(payload.get("champId"))

    rows = payload.get("allChamps")
    if not isinstance(rows, list):
        rows = payload.get("champs")
    if not isinstance(rows, list):
        return

    game_id_keys = ("game1Id", "game2Id", "game3Id", "game4Id", "gameId")
    for entry in rows:
        if not isinstance(entry, dict):
            continue
        if samples.champ_id is None:
            for key in ("id", "champId", "season"):
                found = _to_positive_int(entry.get(key))
                if found is not None:
                    samples.champ_id = found
                    break

        candidate_stats: list[dict[str, Any]] = []
        my_stat = entry.get("myStat")
        if isinstance(my_stat, dict):
            candidate_stats.append(my_stat)
        stat_list = entry.get("stat")
        if isinstance(stat_list, list):
            candidate_stats.extend(item for item in stat_list if isinstance(item, dict))

        for stat in candidate_stats:
            if samples.champ_id is None:
                found = _to_positive_int(stat.get("champId"))
                if found is not None:
                    samples.champ_id = found
            if samples.game_id is None:
                for key in game_id_keys:
                    found = _to_positive_int(stat.get(key))
                    if found is not None:
                        samples.game_id = found
                        break
            if samples.arena_id is None:
                found = _to_positive_int(stat.get("arenaId"))
                if found is not None:
                    samples.arena_id = found


def _update_sample_ids(controller: str, payload: Any, samples: SampleIds) -> None:
    if not isinstance(payload, dict):
        return
    if controller == "GetAllChampsWS":
        _extract_from_champ_rows(payload, samples=samples)
        if samples.champ_id is None:
            samples.champ_id = _extract_id_from_rows(
                payload,
                direct_keys=("champId",),
                list_keys=("allChamps", "champs", "data", "result"),
                row_id_keys=("id", "champId", "season"),
            )
    elif controller == "GetChampArenaDataWS":
        if samples.champ_id is None:
            samples.champ_id = _to_positive_int(payload.get("champId"))
        if samples.arena_id is None:
            samples.arena_id = _to_positive_int(payload.get("activeArenaId"))
    elif controller == "FetchTradeTableWS" and samples.trade_id is None:
        samples.trade_id = _extract_id_from_rows(
            payload,
            list_keys=("rows", "data", "items", "trades", "result"),
            row_id_keys=("id", "tradeId"),
        )
    elif controller == "FetchExchangeTableWS" and samples.exchange_id is None:
        samples.exchange_id = _extract_id_from_rows(
            payload,
            list_keys=("rows", "data", "items", "exchanges", "result"),
            row_id_keys=("id", "exchangeId"),
        )
    elif controller == "FetchArenaTableWS" and samples.arena_id is None:
        samples.arena_id = _extract_id_from_rows(
            payload,
            list_keys=("rows", "data", "items", "arenas", "result"),
            row_id_keys=("id", "arenaId"),
        )
    elif (
        controller in {"FetchBestResultTableWS", "FetchUserResultMyTableWS", "FetchUserResultNewsTableWS"}
        and samples.game_id is None
    ):
        samples.game_id = _extract_id_from_rows(
            payload,
            list_keys=("rows", "data", "items", "games", "result"),
            row_id_keys=("gameId",),
        )
    elif controller == "CheckActiveArenaWS" and samples.arena_id is None:
        samples.arena_id = _to_positive_int(payload.get("activeArenaId"))
    elif controller == "SearchUserWS" and samples.user_id is None:
        samples.user_id = _extract_id_from_rows(
            payload,
            list_keys=("result", "users", "data"),
            row_id_keys=("id", "userId"),
        )


def _table_query(url: str, params: dict[str, Any], *, limit: int = 5, offset: int = 0) -> dict[str, Any]:
    return {
        "url": url,
        "dataType": 3,
        "limit": limit,
        "offset": offset,
        "params": params,
    }


def build_probe_catalog() -> list[ProbeSpec]:
    """Build the ordered, strictly read-only probe catalog."""
    return [
        # Public / read-only discovery probes first
        ProbeSpec("GetPlayersOnlineCountWS", lambda _s, _d, _y: None),
        ProbeSpec("GetPlayersOnlineMapWS", lambda _s, _d, _y: None),
        ProbeSpec("CheckMaintenanceWS", lambda _s, _d, _y: None),
        ProbeSpec("GetEconomyDataWS", lambda _s, _d, _y: None),
        ProbeSpec("GetEqQualityWS", lambda _s, _d, _y: None),
        ProbeSpec("GetRewardsTableWS", lambda _s, _d, _y: {"season": 0}),
        ProbeSpec("GetServersStatsWS", lambda _s, _d, _y: {"env": "prod", "server": "main1"}),
        ProbeSpec("GetSkillPointsTableWS", lambda _s, _d, _y: {"type": "mastery"}),
        ProbeSpec("GetAllChampsWS", lambda _s, _d, _y: None),
        ProbeSpec("GetChampArenaDataWS", lambda _s, _d, _y: None),
        ProbeSpec("GetEmcDataWS", lambda _s, _d, _y: None),
        ProbeSpec("GetInitiationDataWS", lambda _s, _d, _y: None),
        ProbeSpec("GetConvertLogWS", lambda _s, _d, _y: None),
        ProbeSpec("GetNewTradeDataWS", lambda _s, _d, _y: {"category": 1}),
        ProbeSpec("GetBurnDataWS", lambda _s, _d, _y: {"itemType": "1"}),
        ProbeSpec(
            "GetMarketPriceWS",
            lambda _s, _d, _y: {"cat1": 0, "cat2": 0, "cat3": 0, "cat4": 0, "itemType": "1"},
        ),
        ProbeSpec("GetEstPriceWS", lambda _s, _d, _y: {"itemType": "1", "coinClass": ""}),
        ProbeSpec(
            "GetRatesGraphDataWS",
            lambda _s, d, _y: {"dateFrom": d, "item": "M", "currency": "USD"},
        ),
        ProbeSpec("GetBestOfferTradeWS", lambda _s, _d, _y: {"itemType": "1", "itemPrice": 1}),
        ProbeSpec("CheckChampRewardIssuedWS", lambda _s, _d, _y: None),
        ProbeSpec(
            "FetchTradeTableWS",
            lambda s, _d, _y: _table_query(
                "/marketplace",
                {
                    "userId": s.operator_user_id,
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
        ),
        ProbeSpec(
            "FetchExchangeTableWS",
            lambda s, _d, _y: _table_query("/exchanges", {"userId": s.operator_user_id, "type": 1}),
        ),
        ProbeSpec(
            "FetchArenaTableWS",
            lambda _s, _d, _y: _table_query("/arenas", {"userId": None, "level": 0, "type": 0}),
        ),
        ProbeSpec(
            "FetchUserWorthTableWS",
            lambda s, _d, _y: _table_query("/economy", {"userId": s.operator_user_id}),
        ),
        ProbeSpec(
            "FetchUserResultMyTableWS",
            lambda s, _d, _y: _table_query(
                "/my-games",
                {
                    "userId": s.operator_user_id,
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
        ),
        ProbeSpec(
            "FetchUserResultNewsTableWS",
            lambda _s, _d, _y: _table_query(
                "/news",
                {"userId": None, "season": 0, "sortBy": "", "reward": None},
            ),
        ),
        ProbeSpec(
            "FetchChampBestResultTableWS",
            lambda s, _d, _y: _table_query(
                "/championship",
                {"userId": s.operator_user_id, "champId": s.champ_id},
            ),
            required_sample="champ_id",
        ),
        ProbeSpec(
            "FetchLevelStatTableWS",
            lambda _s, _d, _y: _table_query(
                "/statistics",
                {"userId": None, "season": 0, "sortBy": "timeAll"},
            ),
        ),
        ProbeSpec(
            "FetchNftTableWS",
            lambda s, _d, _y: _table_query("/emc", {"userId": s.operator_user_id}),
        ),
        ProbeSpec(
            "FetchChatMessageTableWS",
            lambda _s, _d, _y: _table_query(
                "/chat-history",
                {"userId": None, "channelId": None, "template": ""},
            ),
        ),
        ProbeSpec(
            "FetchPlayersOnlineTableWS",
            lambda s, _d, _y: _table_query("/players-online", {"userId": s.operator_user_id}),
        ),
        ProbeSpec(
            "FetchBestResultTableWS",
            lambda s, _d, _y: _table_query(
                "/ranking",
                {
                    "userId": s.operator_user_id,
                    "level": 1,
                    "sizeX": 9,
                    "sizeY": 9,
                    "mines": 10,
                    "nfOnly": False,
                    "sortBy": "duration",
                    "season": 0,
                },
            ),
        ),
        ProbeSpec(
            "FetchUserStatTableWS",
            lambda s, _d, _y: _table_query(
                "/best-players",
                {
                    "userId": s.operator_user_id,
                    "season": 0,
                    "country": None,
                    "sortBy": "score",
                    "brLevel": None,
                },
            ),
        ),
        ProbeSpec(
            "FetchArenaBestResultTableWS",
            lambda s, _d, _y: _table_query(
                "/best-players/arena",
                {
                    "userId": s.operator_user_id,
                    "season": 0,
                    "country": None,
                    "arenaType": 0,
                    "arenaLevel": 0,
                },
            ),
        ),
        ProbeSpec("SearchUserWS", lambda _s, _d, _y: {"query": "alex", "isFinal": False}),
        ProbeSpec(
            "FetchQuestTableWS",
            lambda s, _d, _y: _table_query(f"/quests/{s.user_id}", {"userId": s.user_id}),
            required_sample="user_id",
        ),
        # Sample-ID-dependent public probes (skip gracefully when ID unavailable)
        ProbeSpec(
            "GetUserDetailDataWS",
            lambda s, _d, _y: {"popupRandId": None, "userId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetUserInfoWS",
            lambda s, _d, _y: {"userId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetUserItemsWS",
            lambda s, _d, _y: {"userId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetStatAggregateWS",
            lambda s, _d, _y: {"userId": s.user_id, "season": 0},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetWorthGraphDataWS",
            lambda s, d, _y: {"dateFrom": d, "currency": "USD", "userId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetNftWS",
            lambda s, _d, _y: {"isUpdate": False, "userId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetRecapWS",
            lambda s, _d, y: {"userId": s.user_id, "year": y},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetNewExchangeDataWS",
            lambda s, _d, _y: {"buyerId": s.user_id},
            required_sample="user_id",
        ),
        ProbeSpec(
            "GetTradeDetailDataWS",
            lambda s, _d, _y: {"tradeId": s.trade_id, "tradeDetailVisit": False},
            required_sample="trade_id",
        ),
        ProbeSpec(
            "GetExchangeDetailDataWS",
            lambda s, _d, _y: {"exchangeId": s.exchange_id},
            required_sample="exchange_id",
        ),
        ProbeSpec(
            "GetArenaDetailDataWS",
            lambda s, _d, _y: {"arenaId": s.arena_id},
            required_sample="arena_id",
        ),
        ProbeSpec(
            "GetChampLobbiesWS",
            lambda s, _d, _y: {"champId": s.champ_id},
            required_sample="champ_id",
        ),
        ProbeSpec(
            "GetHauntedBoardsWS",
            lambda s, _d, _y: {"champId": s.champ_id},
            required_sample="champ_id",
        ),
        ProbeSpec(
            "GetGameSeriesWS",
            lambda s, _d, _y: {"gameId": s.game_id, "category": "mastery"},
            required_sample="game_id",
        ),
        ProbeSpec(
            "GetCustomTalentsDataWS",
            lambda s, _d, _y: {"userId": s.user_id},
            required_sample="user_id",
        ),
        # Build-1089 optional read-only probes (skipped gracefully when absent from registry)
        ProbeSpec("GetAllTalentsWS", lambda _s, _d, _y: {"page": 1}, optional=True),
        ProbeSpec(
            "GetGuessesWS",
            lambda s, _d, _y: {"gameId": s.game_id},
            required_sample="game_id",
            optional=True,
        ),
        ProbeSpec(
            "GetWinChanceWS",
            lambda s, _d, _y: {"gameId": s.game_id},
            required_sample="game_id",
            optional=True,
        ),
        # M34 reclassified read/bootstrap probes
        ProbeSpec("InitBillingWS", lambda _s, _d, _y: None, requires_auth=True, optional=True),
        ProbeSpec(
            "AnalyseBoardWS",
            lambda s, _d, _y: {"gameId": s.game_id},
            required_sample="game_id",
            optional=True,
        ),
        # Remaining static/public read-only probes
        ProbeSpec("GetShopDataWS", lambda _s, _d, _y: None),
        ProbeSpec("GetEventShopDataWS", lambda _s, _d, _y: None),
        ProbeSpec(
            "GetDifficultyWS",
            lambda _s, _d, _y: {"level": 1, "sizeX": 9, "sizeY": 9, "mines": 10, "isDuelNg": False},
        ),
        ProbeSpec("GetMinesLimitWS", lambda _s, _d, _y: {"sizeX": 9, "sizeY": 9, "mines": 10}),
        ProbeSpec("GetRanksTableWS", lambda _s, _d, _y: None),
        ProbeSpec("GetHofTableWS", lambda _s, _d, _y: None),
        ProbeSpec("GetTalentPointsTableWS", lambda _s, _d, _y: None),
        ProbeSpec("GetMercySystemWS", lambda _s, _d, _y: None),
        ProbeSpec("GetScoresTableWS", lambda _s, _d, _y: {"level": 1, "step": 1, "season": 0}),
        # Authenticated-only read-only probes
        ProbeSpec("GetWalletDataWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetSessionsWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetEquipmentDataWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetTalentsDataWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetQuestsWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetArenaDataWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("CheckActiveArenaWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("CheckSpecialOffersWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("CheckExchangesExistWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("CheckSuccessExchangesWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("CheckSuccessTradesWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetActiveDuelWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetPvpDataWS", lambda _s, _d, _y: None, requires_auth=True),
        ProbeSpec("GetWheelDataWS", lambda _s, _d, _y: {"initRender": True}, requires_auth=True),
        ProbeSpec("GetSendFriendQuestDataWS", lambda _s, _d, _y: {"friendId": -1}, requires_auth=True),
    ]


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _sanitize_error_message(message: str) -> str:
    redacted = _CONNECT_SID_VALUE_RE.sub(REDACTED_VALUE, message)
    if len(redacted) > 200:
        return f"{redacted[:200]}...<truncated>"
    return redacted


async def _bootstrap_client(
    *,
    config: ClientConfig,
    session_file: Path | None,
    guest_only: bool,
    no_guest_fallback: bool,
) -> tuple[MinesweeperClient, str, str]:
    """Create, version-sync, and connect a main-role client in auth or guest mode."""
    if guest_only or session_file is None:
        client = MinesweeperClient(config)
        try:
            await client.authorize()
            await client.connect_role("main")
            status = "skipped_guest_only" if guest_only else "not_provided"
            return client, "guest", status
        except BaseException:
            await client.close()
            raise

    try:
        client = await MinesweeperClient.from_session_file(session_file, config=config)
    except SessionExpiredError:
        if no_guest_fallback:
            raise
        guest_client = MinesweeperClient(config)
        try:
            await guest_client.authorize()
            await guest_client.connect_role("main")
            return guest_client, "guest_fallback", "expired"
        except BaseException:
            await guest_client.close()
            raise

    try:
        await client.refresh_client_version()
        await client.connect_role("main")
        return client, "authenticated", "active"
    except BaseException:
        await client.close()
        raise


def _get_operator_user_id(client: MinesweeperClient) -> int | None:
    auth = getattr(client, "auth", None)
    state = getattr(auth, "state", None)
    return _to_positive_int(getattr(state, "user_id", None))


def _resolve_controller_meta(client: MinesweeperClient, controller: str) -> ControllerMetadata | None:
    registry = getattr(client, "controllers", None)
    if registry is not None and hasattr(registry, "has"):
        if not registry.has(controller):
            return None
        return registry.get(controller)  # type: ignore[no-any-return]
    try:
        return client.get_controller(controller)
    except UnknownControllerError:
        return None


def _get_connected_node(client: MinesweeperClient) -> str | None:
    conn = client.roles.get_connection("main")
    return conn.node if conn is not None else None


async def run_verification(
    *,
    session_file: Path | None = None,
    guest_only: bool = False,
    no_guest_fallback: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
    spacing: float = DEFAULT_SPACING,
    probes: list[ProbeSpec] | None = None,
) -> dict[str, Any]:
    """Execute read-only live verification probes and return a redacted report dict."""
    if timeout <= 0:
        raise ValueError("timeout must be > 0")
    if spacing < MIN_SPACING:
        raise ValueError(f"spacing must be >= {MIN_SPACING}")

    config = ClientConfig(
        request_timeout=timeout,
        rate_limit_interval=spacing,
        allow_state_changing=False,
        allow_unsafe_controllers=False,
    )
    probe_list = build_probe_catalog() if probes is None else probes
    now_utc = datetime.now(UTC)
    verified_at = now_utc.isoformat().replace("+00:00", "Z")
    date_from_30d_ms = int((now_utc.timestamp() - 30 * 86400) * 1000)
    # Use a completed past year (2024) rather than a potentially unfinished current/prior year.
    recap_year = min(DEFAULT_RECAP_YEAR, max(2020, now_utc.year - 1))

    client, auth_mode, session_status = await _bootstrap_client(
        config=config,
        session_file=session_file,
        guest_only=guest_only,
        no_guest_fallback=no_guest_fallback,
    )
    results: dict[str, dict[str, Any]] = {}
    samples = SampleIds(operator_user_id=_get_operator_user_id(client))
    connected_roles: set[str] = {"main"}
    failed_roles: dict[str, tuple[str, str]] = {}
    try:
        active_version = getattr(client, "active_client_version", None)
        if active_version is None:
            active_version = client.rpc.client_version
        node = _get_connected_node(client)

        last_probe_monotonic = 0.0
        for spec in probe_list:
            controller = spec.controller
            if spec.requires_auth and auth_mode != "authenticated":
                results[controller] = {
                    "status": "skipped_requires_auth",
                    "response_event": None,
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": 0,
                }
                continue

            meta = _resolve_controller_meta(client, controller)
            if meta is None:
                if spec.optional:
                    results[controller] = {
                        "status": "skipped_not_in_registry",
                        "response_event": None,
                        "payload_type": None,
                        "top_level_keys": [],
                        "payload_preview": None,
                        "elapsed_ms": 0,
                    }
                    continue
                meta = client.get_controller(controller)

            assert_safe_to_probe(controller, meta)

            if spec.required_sample is not None and getattr(samples, spec.required_sample) is None:
                results[controller] = {
                    "status": "skipped_no_sample_id",
                    "required_sample": spec.required_sample,
                    "response_event": None,
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": 0,
                }
                continue

            if meta.role not in connected_roles:
                if meta.role in failed_roles:
                    err_type, err_msg = failed_roles[meta.role]
                    results[controller] = {
                        "status": "skipped_role_unavailable",
                        "role": meta.role,
                        "response_event": None,
                        "payload_type": None,
                        "top_level_keys": [],
                        "payload_preview": None,
                        "elapsed_ms": 0,
                        "error_type": err_type,
                        "error_message": err_msg,
                    }
                    continue
                try:
                    await client.connect_role(meta.role)
                except Exception as exc:
                    err_type = type(exc).__name__
                    err_msg = _sanitize_error_message(str(exc))
                    failed_roles[meta.role] = (err_type, err_msg)
                    results[controller] = {
                        "status": "skipped_role_unavailable",
                        "role": meta.role,
                        "response_event": None,
                        "payload_type": None,
                        "top_level_keys": [],
                        "payload_preview": None,
                        "elapsed_ms": 0,
                        "error_type": err_type,
                        "error_message": err_msg,
                    }
                    continue
                connected_roles.add(meta.role)

            wait_s = spacing - (time.monotonic() - last_probe_monotonic)
            if last_probe_monotonic > 0.0 and wait_s > 0.0:
                await asyncio.sleep(wait_s)

            params = spec.params_factory(samples, date_from_30d_ms, recap_year)
            t0 = time.monotonic()
            try:
                resp = await client.call_rpc(controller, params, timeout=timeout)
            except (RPCTimeoutError, TimeoutError):
                last_probe_monotonic = time.monotonic()
                results[controller] = {
                    "status": "timeout",
                    "response_event": None,
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                }
                continue
            except (RPCResponseError, ServerRPCError) as exc:
                last_probe_monotonic = time.monotonic()
                entry: dict[str, Any] = {
                    "status": "rpc_error",
                    "response_event": getattr(exc, "handler_name", None),
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "error_type": type(exc).__name__,
                    "error_message": _sanitize_error_message(str(exc)),
                }
                results[controller] = entry
                continue
            except Exception as exc:
                last_probe_monotonic = time.monotonic()
                results[controller] = {
                    "status": "error",
                    "response_event": None,
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "error_type": type(exc).__name__,
                    "error_message": _sanitize_error_message(str(exc)),
                }
                continue

            last_probe_monotonic = time.monotonic()
            elapsed_ms = int((time.monotonic() - t0) * 1000)

            if resp is None:
                results[controller] = {
                    "status": "skip_event",
                    "response_event": None,
                    "payload_type": None,
                    "top_level_keys": [],
                    "payload_preview": None,
                    "elapsed_ms": elapsed_ms,
                }
                continue

            payload = resp.payload
            event_name = resp.event_name
            if event_name == "ApiEvent":
                _update_sample_ids(controller, payload, samples)
                redacted_payload = redact_capture_payload(payload)
                compact_preview = compact_payload(redacted_payload)
                schema_summary = _build_schema_contract_summary(payload)
                results[controller] = {
                    "status": "runtime-response-verified",
                    "response_event": event_name,
                    "payload_type": schema_summary["payload_type"],
                    "top_level_keys": schema_summary["top_level_keys"],
                    "payload_preview": compact_preview,
                    "elapsed_ms": elapsed_ms,
                    "schema_contract_summary": schema_summary,
                }
            else:
                redacted_payload = redact_capture_payload(payload)
                compact_preview = compact_payload(redacted_payload)
                results[controller] = {
                    "status": "skip_event",
                    "response_event": event_name,
                    "payload_type": _json_type_name(payload),
                    "top_level_keys": sorted(str(k) for k in payload) if isinstance(payload, dict) else [],
                    "payload_preview": compact_preview,
                    "elapsed_ms": elapsed_ms,
                }
    finally:
        await client.close()

    summary: dict[str, int] = {"total_probed": len(results)}
    for entry in results.values():
        st = str(entry["status"])
        summary[st] = summary.get(st, 0) + 1

    return {
        "verified_at": verified_at,
        "auth_mode": auth_mode,
        "session_status": session_status,
        "active_client_version": active_version,
        "node": node,
        "timeout_seconds": timeout,
        "spacing_seconds": spacing,
        "summary": summary,
        "results": results,
    }


def update_protocol_files(report: dict[str, Any], *, repo_root: Path = REPO_ROOT) -> list[str]:
    """Atomically update runtime_verification in controller JSONs, SCHEMA_COVERAGE, and inventory."""
    ctrl_dir = repo_root / "protocol" / "controllers"
    bundled_dir = repo_root / "src" / "minesweeper_sdk" / "_protocol_data" / "protocol" / "controllers"
    verified_at = report["verified_at"]
    updated: list[str] = []

    for controller, entry in sorted(report.get("results", {}).items()):
        if entry.get("status") != "runtime-response-verified" or entry.get("response_event") != "ApiEvent":
            continue
        ctrl_path = ctrl_dir / f"{controller}.json"
        bundled_path = bundled_dir / f"{controller}.json"
        if not ctrl_path.exists() or not bundled_path.exists():
            continue

        rv = {
            "status": "runtime-response-verified",
            "verified_at": verified_at,
            "source": DEFAULT_OUTPUT_REL,
            "response_event": "ApiEvent",
            "payload_type": entry.get("payload_type"),
        }
        for target_path in (ctrl_path, bundled_path):
            data = json.loads(target_path.read_text(encoding="utf-8"))
            data["runtime_verification"] = rv
            _atomic_write_json(target_path, data)
        updated.append(controller)

    if updated:
        rt_counts: dict[str, int] = {}
        for ctrl_file in sorted(ctrl_dir.glob("*.json")):
            data = json.loads(ctrl_file.read_text(encoding="utf-8"))
            st = str(data.get("runtime_verification", {}).get("status", "static-only"))
            rt_counts[st] = rt_counts.get(st, 0) + 1
        rt_counts = dict(sorted(rt_counts.items()))

        schema_cov_path = repo_root / "protocol" / "analysis" / "SCHEMA_COVERAGE.json"
        if schema_cov_path.exists():
            schema_cov = json.loads(schema_cov_path.read_text(encoding="utf-8"))
            schema_cov["runtime_verification"] = rt_counts
            _atomic_write_json(schema_cov_path, schema_cov)

        inv_path = repo_root / "discovery" / "inventory.json"
        if inv_path.exists():
            inv = json.loads(inv_path.read_text(encoding="utf-8"))
            inv.setdefault("protocol_catalog", {})["combined_runtime_verification"] = rt_counts
            _atomic_write_json(inv_path, inv)

    return updated


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run strictly read-only live RPC verification and emit redacted evidence."
    )
    parser.add_argument(
        "--session-file",
        type=Path,
        default=None,
        help="Optional local session file (never modified). Ignored if --guest-only is set.",
    )
    parser.add_argument(
        "--no-guest-fallback",
        action="store_true",
        help="Exit non-zero if session restore fails with SessionExpiredError instead of falling back to guest mode.",
    )
    parser.add_argument(
        "--guest-only",
        action="store_true",
        help="Explicitly run in public/guest mode without reading any session file.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Per-RPC timeout in seconds (default: {DEFAULT_TIMEOUT}).",
    )
    parser.add_argument(
        "--spacing",
        type=float,
        default=DEFAULT_SPACING,
        help=f"Minimum delay between probes in seconds (default: {DEFAULT_SPACING}, min: {MIN_SPACING}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / DEFAULT_OUTPUT_REL,
        help=f"Output path for redacted verification JSON (default: {DEFAULT_OUTPUT_REL}).",
    )
    parser.add_argument(
        "--update-protocol",
        action="store_true",
        help="Atomically update runtime_verification in protocol and bundled SDK controller files for ApiEvent successes.",
    )
    args = parser.parse_args(argv)
    if args.spacing < MIN_SPACING:
        parser.error(f"--spacing must be >= {MIN_SPACING}")
    if args.timeout <= 0:
        parser.error("--timeout must be > 0")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = asyncio.run(
            run_verification(
                session_file=args.session_file,
                guest_only=args.guest_only,
                no_guest_fallback=args.no_guest_fallback,
                timeout=args.timeout,
                spacing=args.spacing,
            )
        )
    except SessionExpiredError:
        print("Session expired and --no-guest-fallback was specified; exiting without probe.", file=sys.stderr)
        return 1

    _atomic_write_json(args.output, report)
    updated_count = 0
    if args.update_protocol:
        updated_count = len(update_protocol_files(report))

    print(
        json.dumps(
            {
                "auth_mode": report["auth_mode"],
                "session_status": report["session_status"],
                "active_client_version": report["active_client_version"],
                "node": report["node"],
                "output": str(args.output),
                "summary": report["summary"],
                "protocol_updated_count": updated_count,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
