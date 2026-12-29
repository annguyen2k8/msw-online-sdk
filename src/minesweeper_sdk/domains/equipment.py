"""Equipment, inventory, and talents domain service (read-only)."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ..models import (
    CustomTalentDetail,
    CustomTalentsSnapshot,
    EquipmentSnapshot,
    MercySystemSnapshot,
    TalentPointsTableSnapshot,
    TalentsSnapshot,
)
from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class EquipmentQualityInfo:
    """Equipment quality metadata returned by GetEqQualityWS.

    `eq_quality` preserves the observed payload value. Upstream semantic mapping of quality
    IDs/names is not verified in-repo; unknown fields are preserved in `extra`/`raw_payload`.
    """

    eq_quality: dict[str, Any]
    extra: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        # Backward-compatible shape: historical API returned only eq_quality.
        return {"eq_quality": dict(self.eq_quality)}


@dataclass(frozen=True, slots=True)
class UserItemsInventory:
    """User items and equipment snapshot returned by GetUserItemsWS.

    Field presence is based on callsite/static evidence; item/equipment internal structures
    and display names are not verified. Unknown fields and raw payload are preserved.
    """

    user_id: int | None
    user_coins: int | float | None
    items: Any
    eq: Any
    tokens_used: Any
    ct: Any
    custom_talent_data: Any
    extra: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        # Backward-compatible shape: historical API returned known fields only.
        return {
            "user_id": self.user_id,
            "user_coins": self.user_coins,
            "items": self.items,
            "eq": self.eq,
            "tokens_used": self.tokens_used,
            "ct": self.ct,
            "custom_talent_data": self.custom_talent_data,
        }


@dataclass(frozen=True, slots=True)
class SkillPointsTable:
    """Skill points progression table returned by GetSkillPointsTableWS.

    Request field `type` and payload fields `type/result` are static-callsite observed
    (not runtime-verified in protocol schema). Unknown fields and raw payload are preserved.
    """

    skill_type: str
    result: Any
    extra: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        # Backward-compatible keys retained; raw_payload included when available.
        out = {"skill_type": self.skill_type, "result": self.result, "extra": dict(self.extra)}
        if self.raw_payload is not None:
            out["raw_payload"] = dict(self.raw_payload)
        return out


class EquipmentService:
    """Read-only equipment, inventory, and talent queries."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    async def get_equipment_data(self, *, timeout: float | None = None) -> EquipmentSnapshot | None:
        """Fetch equipment slots, boosts, and available items via GetEquipmentDataWS."""
        resp = await self._client.call_rpc("GetEquipmentDataWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            known = {"userStat", "availableEqItems", "slots", "refreshment", "actualBoosts", "bonuses", "eliteAdded"}
            return EquipmentSnapshot(
                user_stat=p.get("userStat"),
                available_eq_items=p.get("availableEqItems"),
                slots=p.get("slots"),
                refreshment=p.get("refreshment"),
                actual_boosts=p.get("actualBoosts"),
                bonuses=p.get("bonuses"),
                elite_added=p.get("eliteAdded"),
                extra={k: v for k, v in p.items() if k not in known},
                raw_payload=dict(p),
            )
        return None

    async def get_talents_data(self, *, timeout: float | None = None) -> TalentsSnapshot | None:
        """Fetch talent tree data via GetTalentsDataWS."""
        resp = await self._client.call_rpc("GetTalentsDataWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            return TalentsSnapshot(data=dict(resp.payload), raw_payload=dict(resp.payload))
        return None

    async def get_talent_points_table(self, *, timeout: float | None = None) -> TalentPointsTableSnapshot | None:
        """Fetch experience-to-talent-points progression table via GetTalentPointsTableWS.

        Returns a dict-like snapshot preserving raw payload. Verified top-level field is
        `expToTp` (protocol runtime-response-verified); unknown fields are preserved.
        """
        resp = await self._client.call_rpc("GetTalentPointsTableWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return TalentPointsTableSnapshot(
                exp_to_tp=p.get("expToTp"),
                extra={k: v for k, v in p.items() if k != "expToTp"},
                raw_payload=dict(p),
            )
        return None

    async def get_mercy_system(self, *, timeout: float | None = None) -> MercySystemSnapshot | None:
        """Fetch mercy system status via GetMercySystemWS.

        Returns a dict-like snapshot preserving raw payload. Verified top-level field is
        `mercySystem` (protocol runtime-response-verified); unknown fields are preserved.
        """
        resp = await self._client.call_rpc("GetMercySystemWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return MercySystemSnapshot(
                mercy_system=p.get("mercySystem"),
                extra={k: v for k, v in p.items() if k != "mercySystem"},
                raw_payload=dict(p),
            )
        return None

    async def get_equipment_quality(self, *, timeout: float | None = None) -> EquipmentQualityInfo | None:
        """Fetch equipment quality tiers via GetEqQualityWS."""
        resp = await self._client.call_rpc("GetEqQualityWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            raw = p.get("eqQuality")
            eq_quality = raw if isinstance(raw, dict) else dict(p)
            extra = {k: v for k, v in p.items() if k != "eqQuality"}
            return EquipmentQualityInfo(eq_quality=eq_quality, extra=extra, raw_payload=dict(p))
        return None

    async def get_user_items(
        self,
        user_id: int | None = None,
        *,
        timeout: float | None = None,
    ) -> UserItemsInventory | None:
        """Fetch public/user item inventory via GetUserItemsWS."""
        uid = require_positive_int(user_id, "user_id") if user_id is not None else self._client.auth.state.user_id or 0
        resp = await self._client.call_rpc("GetUserItemsWS", {"userId": uid}, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            known = {"userId", "userCoins", "items", "eq", "tokensUsed", "ct", "customTalentData"}
            return UserItemsInventory(
                user_id=p.get("userId"),
                user_coins=p.get("userCoins"),
                items=p.get("items"),
                eq=p.get("eq"),
                tokens_used=p.get("tokensUsed"),
                ct=p.get("ct"),
                custom_talent_data=p.get("customTalentData"),
                extra={k: v for k, v in p.items() if k not in known},
                raw_payload=dict(p),
            )
        return None

    async def get_custom_talents_data(
        self,
        user_id: int | None = None,
        *,
        timeout: float | None = None,
    ) -> CustomTalentsSnapshot | None:
        """Fetch custom talents data via GetCustomTalentsDataWS."""
        uid = require_positive_int(user_id, "user_id") if user_id is not None else self._client.auth.state.user_id or 0
        resp = await self._client.call_rpc("GetCustomTalentsDataWS", {"userId": uid}, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            known = {"userItems", "userCt", "customTalentData", "maxSlots", "sales", "user", "estPrice"}
            return CustomTalentsSnapshot(
                user_items=p.get("userItems"),
                user_ct=p.get("userCt"),
                custom_talent_data=p.get("customTalentData"),
                max_slots=p.get("maxSlots"),
                sales=p.get("sales"),
                user=p.get("user"),
                est_price=p.get("estPrice"),
                extra={k: v for k, v in p.items() if k not in known},
                raw_payload=dict(p),
            )
        return None

    async def get_skill_points_table(
        self,
        skill_type: str = "mastery",
        *,
        timeout: float | None = None,
    ) -> SkillPointsTable | None:
        """Fetch skill points progression table via GetSkillPointsTableWS ('mastery' or 'ws')."""
        if not skill_type.strip():
            raise ValidationError("skill_type must be non-empty (e.g. 'mastery' or 'ws')")
        resp = await self._client.call_rpc(
            "GetSkillPointsTableWS",
            {"type": skill_type.strip()},
            timeout=timeout,
        )
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return SkillPointsTable(
                skill_type=str(p.get("type", skill_type)),
                result=p.get("result"),
                extra={k: v for k, v in p.items() if k not in ("type", "result")},
                raw_payload=dict(p),
            )
        return None

    async def get_custom_talent_detail(
        self,
        talent_id: int,
        *,
        timeout: float | None = None,
    ) -> CustomTalentDetail | None:
        """Fetch details for a specific custom talent via GetCustomTalentDetailDataWS."""
        require_positive_int(talent_id, "talent_id")
        resp = await self._client.call_rpc(
            "GetCustomTalentDetailDataWS",
            {"talentId": talent_id},
            timeout=timeout,
        )
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            known = {"talent", "logs", "userData", "trade", "estPrice", "inUse"}
            return CustomTalentDetail(
                talent=p.get("talent"),
                logs=p.get("logs"),
                user_data=p.get("userData"),
                trade=p.get("trade"),
                est_price=p.get("estPrice"),
                in_use=p.get("inUse"),
                extra={k: v for k, v in p.items() if k not in known},
                raw_payload=dict(p),
            )
        return None

    async def get_burn_data(
        self,
        item_type: str,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch item burn configuration/data via GetBurnDataWS."""
        if not str(item_type).strip():
            raise ValidationError("item_type must be non-empty")
        resp = await self._client.call_rpc("GetBurnDataWS", {"itemType": str(item_type)}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_initiation_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch equipment initiation data via GetInitiationDataWS."""
        resp = await self._client.call_rpc("GetInitiationDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_all_talents(
        self,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch all talents via GetAllTalentsWS (build 1089, read-only)."""
        if params is not None and not isinstance(params, dict):
            raise ValidationError("params must be a dict or None")
        resp = await self._client.call_rpc("GetAllTalentsWS", dict(params or {}), timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None
