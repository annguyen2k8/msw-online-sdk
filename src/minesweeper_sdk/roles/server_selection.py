"""Role-aware server selection and failover integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import aiohttp

from ..config import ClientConfig
from ..rpc.correlation import PendingRequestTracker
from ..server_selection import ServerSelectionDecision, ServerSelector


@dataclass(frozen=True, slots=True)
class FailoverResult:
    """Outcome of a failover attempt."""

    switched: bool
    from_node: str | None
    to_node: str | None
    reason: str
    decision: ServerSelectionDecision | None = None


# Roles whose node is bound to user/session identity; switching node can break session semantics.
_IDENTITY_BOUND_ROLES = {"main", "hint"}


class RoleFailoverManager:
    """Coordinates safe server failover for role connections."""

    def __init__(
        self,
        *,
        config: ClientConfig,
        selector: ServerSelector,
        tracker: PendingRequestTracker,
    ) -> None:
        self._config = config
        self.selector = selector
        self._tracker = tracker
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock(self, role: str) -> asyncio.Lock:
        lock = self._locks.get(role)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[role] = lock
        return lock

    async def select_node(
        self,
        http_session: aiohttp.ClientSession,
        role: str,
        *,
        current_node: str | None = None,
    ) -> ServerSelectionDecision:
        if role == "game":
            candidates = [c.node_id for c in self.selector.candidates_for_role(role)]
            return ServerSelectionDecision(current_node, self.selector.mode, "game role requires explicit node", tuple(candidates), ())
        if role in _IDENTITY_BOUND_ROLES:
            candidates = [c.node_id for c in self.selector.candidates_for_role(role)]
            return ServerSelectionDecision(current_node, self.selector.mode, f"{role} node is identity-bound; refusing automatic selection", tuple(candidates), ())
        return await self.selector.select_best(http_session, role, current_node=current_node)

    async def maybe_failover(
        self,
        *,
        role: str,
        current_node: str | None,
        http_session: aiohttp.ClientSession,
        connect_fn,
    ) -> FailoverResult:
        """Attempt failover if safe. connect_fn(role, node=...) must connect role."""
        async with self._lock(role):
            if role == "game":
                return FailoverResult(False, current_node, None, "game role failover requires explicit node")
            if role in _IDENTITY_BOUND_ROLES:
                return FailoverResult(False, current_node, None, f"{role} node is identity-bound; refusing failover")
            if self.selector.mode == "manual":
                return FailoverResult(False, current_node, None, "manual server selection mode; refusing automatic failover")

            if current_node is None:
                decision = await self.select_node(http_session, role, current_node=None)
                if decision.selected_node is None:
                    return FailoverResult(False, None, None, decision.reason, decision)
                await connect_fn(role, node=decision.selected_node)
                self.selector.note_switch(role)
                self.selector.clear_failure(decision.selected_node)
                return FailoverResult(True, None, decision.selected_node, decision.reason, decision)

            if not self.selector.should_failover(current_node):
                return FailoverResult(False, current_node, None, "failure threshold not reached")

            # Safety: no switch when RPC pending for this node.
            if self._tracker.pending_count_for_node(current_node) > 0:
                return FailoverResult(False, current_node, None, "pending RPCs on current node; refusing failover")

            if not self.selector.can_failover(role):
                return FailoverResult(False, current_node, None, "failover limit reached")

            if not self.selector.can_switch(role):
                return FailoverResult(False, current_node, None, "cooldown active")

            decision = await self.select_node(http_session, role, current_node=current_node)
            if decision.selected_node is None or decision.selected_node == current_node:
                return FailoverResult(False, current_node, None, decision.reason, decision)

            await connect_fn(role, node=decision.selected_node)
            self.selector.note_switch(role)
            self.selector.clear_failure(decision.selected_node)
            return FailoverResult(True, current_node, decision.selected_node, decision.reason, decision)
