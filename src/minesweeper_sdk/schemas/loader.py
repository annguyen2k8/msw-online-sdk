"""Schema and protocol catalog loader with explicit 6-tier safety classification."""

import json
from pathlib import Path
from typing import Any

from ..models import ControllerMetadata, EventMetadata, SafetyClass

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
_SESSION_SCOPED_EXACT = {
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
    "InitBillingWS",
    "InitChatWS",
}
_EXPLICIT_STATE_CHANGING = {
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
}
_EXPLICIT_PUBLIC_READ_ONLY = {
    "AnalyseBoardWS",
    "SyncLobbyStateWS",
}
_PUBLIC_READ_PREFIXES = ("Get", "Fetch", "Search", "Check")


def classify_controller_safety(ctrl: dict[str, Any]) -> SafetyClass:
    """Classify a controller into one of the 6 explicit SafetyClass tiers."""
    name = ctrl["controller"]
    category = ctrl.get("category", "general")
    flags = ctrl.get("flags", {})
    comm_class = ctrl.get("communication_class", "unknown")
    req_kind = ctrl.get("request_schema", {}).get("kind", "unknown")

    if category == "moderation_and_admin" or name.startswith(_ADMIN_PREFIXES):
        return SafetyClass.ADMINISTRATIVE
    if flags.get("sensitiveRequest") or flags.get("closesSession") or any(s in name for s in _SENSITIVE_SUBSTRINGS):
        return SafetyClass.SENSITIVE
    if name in _EXPLICIT_STATE_CHANGING:
        return SafetyClass.STATE_CHANGING
    if name in _EXPLICIT_PUBLIC_READ_ONLY:
        return SafetyClass.PUBLIC_READ_ONLY
    if name in _SESSION_SCOPED_EXACT:
        return SafetyClass.SESSION_SCOPED
    if comm_class == "unknown" or req_kind == "unknown":
        return SafetyClass.UNKNOWN
    if name.startswith(_STATE_CHANGING_PREFIXES):
        return SafetyClass.STATE_CHANGING
    if name.startswith(_PUBLIC_READ_PREFIXES):
        return SafetyClass.PUBLIC_READ_ONLY
    return SafetyClass.UNKNOWN


class SchemaLoader:
    """Loads the 250-controller protocol catalog, schemas, and event definitions."""

    def __init__(self, protocol_root: Path) -> None:
        self._root = protocol_root

    def load_controllers(self) -> dict[str, ControllerMetadata]:
        ctrl_dir = self._root / "protocol" / "controllers"
        if not ctrl_dir.exists():
            return {}
        result: dict[str, ControllerMetadata] = {}
        for p in sorted(ctrl_dir.glob("*.json")):
            raw = json.loads(p.read_text(encoding="utf-8"))
            req = raw.get("request_schema", {})
            resp = raw.get("response_schema", {})
            flags = raw.get("flags", {})
            rt = raw.get("runtime_verification", {})
            name = raw["controller"]
            safety = classify_controller_safety(raw)
            is_safe = safety in (SafetyClass.PUBLIC_READ_ONLY, SafetyClass.SESSION_SCOPED)
            result[name] = ControllerMetadata(
                controller=name,
                role=raw["role"],
                category=raw.get("category", "general"),
                communication_class=raw.get("communication_class", "unknown"),
                mapping_completeness=raw.get("mapping_completeness", "partial"),
                runtime_status=rt.get("status", "static-only"),
                confidence=raw.get("confidence", "medium"),
                request_kind=req.get("kind", "unknown"),
                nullable_request=bool(req.get("nullable", False)),
                request_fields=dict(req.get("fields", {})),
                associated_event=resp.get("associated_event", "ApiEvent"),
                skip_rate_limit=bool(flags.get("skipRateLimit", False)),
                limited_functionality=bool(flags.get("limitedFunctionality", False)),
                closes_session=bool(flags.get("closesSession", False)),
                sensitive_request=bool(flags.get("sensitiveRequest", False)),
                safety_class=safety,
                is_safe_public=is_safe,
            )
        return result

    def load_events(self) -> dict[str, EventMetadata]:
        ev_path = self._root / "protocol" / "EVENT_CATALOG.json"
        if not ev_path.exists():
            return {}
        raw = json.loads(ev_path.read_text(encoding="utf-8"))
        events: dict[str, EventMetadata] = {}
        for item in raw.get("typed_events", []):
            events[item["event_name"]] = EventMetadata(
                event_name=item["event_name"],
                category=item["category"],
                direction=item["direction"],
                runtime_status=item["runtime_status"],
                minified_class=item.get("minified_class"),
                correlation_id_behavior=item.get("correlation_id_behavior"),
            )
        for item in raw.get("protocol_events", []):
            events[item["event_name"]] = EventMetadata(
                event_name=item["event_name"],
                category=item["category"],
                direction=item["direction"],
                runtime_status=item["runtime_status"],
            )
        return events
