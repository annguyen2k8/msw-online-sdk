"""Equipment, inventory, and talents domain service (read-only)."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..exceptions import ValidationError
from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class EquipmentQualityInfo:
    """Equipment quality metadata returned by GetEqQualityWS."""

    eq_quality: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"eq_quality": dict(self.eq_quality)}


@dataclass(frozen=True, slots=True)
class UserItemsInventory:
    """User items and equipment snapshot returned by GetUserItemsWS."""

    user_id: int | None
    user_coins: int | float | None
    items: Any
    eq: Any
    tokens_used: Any
    ct: Any
    custom_talent_data: Any

    def to_dict(self) -> dict[str, Any]:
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
    """Skill points progression table returned by GetSkillPointsTableWS."""

    skill_type: str
    result: Any
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"skill_type": self.skill_type, "result": self.result, "extra": dict(self.extra)}


class EquipmentService:
    """Read-only equipment, inventory, and talent queries."""

    def __init__(self, client: "MinesweeperClient") -> None:
        self._client = client

    async def get_equipment_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch equipment slots, boosts, and available items via GetEquipmentDataWS."""
        resp = await self._client.call_rpc("GetEquipmentDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_talents_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch talent tree data via GetTalentsDataWS."""
        resp = await self._client.call_rpc("GetTalentsDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_talent_points_table(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch experience-to-talent-points progression table via GetTalentPointsTableWS."""
        resp = await self._client.call_rpc("GetTalentPointsTableWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_mercy_system(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch mercy system status via GetMercySystemWS."""
        resp = await self._client.call_rpc("GetMercySystemWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_equipment_quality(self, *, timeout: float | None = None) -> EquipmentQualityInfo | None:
        """Fetch equipment quality tiers via GetEqQualityWS."""
        resp = await self._client.call_rpc("GetEqQualityWS", None, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            raw = resp.payload.get("eqQuality")
            return EquipmentQualityInfo(eq_quality=raw if isinstance(raw, dict) else resp.payload)
        return None

    async def get_user_items(
        self,
        user_id: int | None = None,
        *,
        timeout: float | None = None,
    ) -> UserItemsInventory | None:
        """Fetch public/user item inventory via GetUserItemsWS."""
        if user_id is not None:
            uid = require_positive_int(user_id, "user_id")
        else:
            uid = self._client.auth.state.user_id or 0
        resp = await self._client.call_rpc("GetUserItemsWS", {"userId": uid}, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            p = resp.payload
            return UserItemsInventory(
                user_id=p.get("userId"),
                user_coins=p.get("userCoins"),
                items=p.get("items"),
                eq=p.get("eq"),
                tokens_used=p.get("tokensUsed"),
                ct=p.get("ct"),
                custom_talent_data=p.get("customTalentData"),
            )
        return None

    async def get_custom_talents_data(
        self,
        user_id: int | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch custom talents data via GetCustomTalentsDataWS."""
        if user_id is not None:
            uid = require_positive_int(user_id, "user_id")
        else:
            uid = self._client.auth.state.user_id or 0
        resp = await self._client.call_rpc("GetCustomTalentsDataWS", {"userId": uid}, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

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
            )
        return None

    async def get_custom_talent_detail(
        self,
        talent_id: int,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch details for a specific custom talent via GetCustomTalentDetailDataWS."""
        require_positive_int(talent_id, "talent_id")
        resp = await self._client.call_rpc(
            "GetCustomTalentDetailDataWS",
            {"talentId": talent_id},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None
