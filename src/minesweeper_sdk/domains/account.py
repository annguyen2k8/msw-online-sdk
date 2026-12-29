"""Account, sessions, wallet, and entitlement metadata domain service (never exposes secrets)."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..exceptions import AuthorizationError
from ..models import UserProfileSummary
from ._helpers import require_positive_int

if TYPE_CHECKING:
    from ..client import MinesweeperClient


@dataclass(frozen=True, slots=True)
class AccountEntitlements:
    """Non-secret account and subscription flags from /authorize."""

    user_id: int | None
    is_new_user: bool
    is_premium: bool | None
    is_pro: bool | None
    main_node: str | None
    hint_node: str | None


@dataclass(frozen=True, slots=True)
class UserSessionRecord:
    """Non-secret session entry returned by GetSessionsWS."""

    session_id: int | None
    device: str | None = None
    ip: str | None = None
    created_at: Any = None
    last_active_at: Any = None
    is_current: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "device": self.device,
            "ip": self.ip,
            "created_at": self.created_at,
            "last_active_at": self.last_active_at,
            "is_current": self.is_current,
            "extra": dict(self.extra),
        }


@dataclass(frozen=True, slots=True)
class WalletSummary:
    """Non-secret wallet balance and operations summary from GetWalletDataWS."""

    balance: Any
    operations: list[dict[str, Any]]
    active_withdrawal: Any

    def to_dict(self) -> dict[str, Any]:
        return {
            "balance": self.balance,
            "operations": list(self.operations),
            "active_withdrawal": self.active_withdrawal,
        }


class AccountService:
    """Read-only account entitlement, session list, wallet, and routing metadata."""

    def __init__(self, client: MinesweeperClient) -> None:
        self._client = client

    def get_entitlements(self) -> AccountEntitlements:
        """Return non-secret entitlement metadata from the active in-memory session."""
        st = self._client.auth.state
        return AccountEntitlements(
            user_id=st.user_id,
            is_new_user=st.is_new_user,
            is_premium=st.is_premium,
            is_pro=st.is_pro,
            main_node=st.main_node,
            hint_node=st.hint_node,
        )

    async def get_user_info(
        self,
        user_id: int | None = None,
        *,
        timeout: float | None = None,
    ) -> UserProfileSummary | None:
        """Fetch public user summary via GetUserInfoWS.

        Backward-compatible dict-style access is provided by UserProfileSummary mapping methods.
        """
        uid = user_id if user_id is not None else self._client.auth.state.user_id
        if uid is None:
            raise AuthorizationError("user_id is required when no active session is initialized")
        resp = await self._client.call_rpc("GetUserInfoWS", {"userId": int(uid)}, timeout=timeout)
        if resp and isinstance(resp.payload, dict):
            payload = resp.payload
            user = payload.get("user")
            if isinstance(user, dict) and user.get("id") is not None:
                known = {"id", "username", "country"}
                extra = {k: v for k, v in user.items() if k not in known}
                extra.update({f"payload.{k}": v for k, v in payload.items() if k != "user"})
                return UserProfileSummary(
                    id=int(user["id"]),
                    username=user.get("username"),
                    country=user.get("country"),
                    extra=extra,
                    raw_payload=dict(payload),
                )
            # Preserve unknown shape safely
            return UserProfileSummary(id=int(uid), extra={"payload": dict(payload)}, raw_payload=dict(payload))
        return None

    async def get_sessions(self, *, timeout: float | None = None) -> list[UserSessionRecord]:
        """Fetch active sessions for the authenticated account via GetSessionsWS."""
        if not self._client.auth.is_authenticated:
            raise AuthorizationError("get_sessions() requires an authenticated session")
        resp = await self._client.call_rpc("GetSessionsWS", None, timeout=timeout)
        if not resp or not isinstance(resp.payload, dict):
            return []
        raw_sessions = resp.payload.get("sessions")
        if not isinstance(raw_sessions, list):
            return []
        known = {"id", "sessionId", "device", "ip", "createdAt", "lastActiveAt", "isCurrent"}
        out: list[UserSessionRecord] = []
        for entry in raw_sessions:
            if not isinstance(entry, dict):
                continue
            sid = entry.get("id", entry.get("sessionId"))
            out.append(
                UserSessionRecord(
                    session_id=int(sid) if isinstance(sid, (int, float)) and not isinstance(sid, bool) else None,
                    device=entry.get("device"),
                    ip=entry.get("ip"),
                    created_at=entry.get("createdAt"),
                    last_active_at=entry.get("lastActiveAt"),
                    is_current=entry.get("isCurrent"),
                    extra={k: v for k, v in entry.items() if k not in known},
                )
            )
        return out

    async def get_wallet_data(self, *, timeout: float | None = None) -> WalletSummary | None:
        """Fetch wallet balance and recent operations for the authenticated account via GetWalletDataWS."""
        if not self._client.auth.is_authenticated:
            raise AuthorizationError("get_wallet_data() requires an authenticated session")
        resp = await self._client.call_rpc("GetWalletDataWS", None, timeout=timeout)
        if not resp or not isinstance(resp.payload, dict):
            return None
        p = resp.payload
        ops = p.get("operations")
        return WalletSummary(
            balance=p.get("balance"),
            operations=[o for o in ops if isinstance(o, dict)] if isinstance(ops, list) else [],
            active_withdrawal=p.get("activeWithdrawal"),
        )

    async def get_emc_data(self, *, timeout: float | None = None) -> dict[str, Any] | None:
        """Fetch EMC (emerald coin) data via GetEmcDataWS."""
        resp = await self._client.call_rpc("GetEmcDataWS", None, timeout=timeout)
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_nft(
        self,
        user_id: int | None = None,
        *,
        is_update: bool = False,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch NFT data for a user via GetNftWS.

        The default ``is_update=False`` is safe read-only. Passing ``is_update=True``
        may trigger a backend token-cache refresh.
        """
        uid = user_id if user_id is not None else self._client.auth.state.user_id
        if uid is None:
            raise AuthorizationError("user_id is required when no active session is initialized")
        require_positive_int(uid, "user_id")
        resp = await self._client.call_rpc(
            "GetNftWS",
            {"isUpdate": bool(is_update), "userId": uid},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None

    async def get_recap(
        self,
        year: int,
        *,
        user_id: int | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any] | None:
        """Fetch annual recap data for a user via GetRecapWS."""
        require_positive_int(year, "year")
        uid = user_id if user_id is not None else self._client.auth.state.user_id
        if uid is None:
            raise AuthorizationError("user_id is required when no active session is initialized")
        require_positive_int(uid, "user_id")
        resp = await self._client.call_rpc(
            "GetRecapWS",
            {"userId": uid, "year": year},
            timeout=timeout,
        )
        return resp.payload if resp and isinstance(resp.payload, dict) else None
