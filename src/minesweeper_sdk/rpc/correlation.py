"""Request ID allocation and pending RPC callback correlation."""

import asyncio
from typing import Any

from ..exceptions import ConnectionClosedError, ProtocolError, RPCResponseError
from ..models import RPCResponse


class RequestIdAllocator:
    """Allocates sequential request IDs in [1000, 10000] matching client js.e46."""

    def __init__(self, start: int = 1000, maximum: int = 10000) -> None:
        self._start = start
        self._maximum = maximum
        self._current = start - 1
        self._span = (maximum - start) + 1

    @property
    def span(self) -> int:
        return self._span

    def next_id(self) -> int:
        if self._current >= self._maximum:
            self._current = self._start
        else:
            self._current += 1
        return self._current


class PendingRequestTracker:
    """Tracks in-flight RPC futures keyed by (node, req_id) with collision prevention."""

    def __init__(self) -> None:
        self._pending: dict[tuple[str, int], tuple[str, asyncio.Future[RPCResponse]]] = {}

    def is_pending(self, node: str, req_id: int) -> bool:
        return (node, req_id) in self._pending

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def pending_count_for_node(self, node: str) -> int:
        return sum(1 for k in self._pending if k[0] == node)

    def allocate_and_register(
        self,
        allocator: RequestIdAllocator,
        node: str,
        controller: str,
    ) -> tuple[int, asyncio.Future[RPCResponse]]:
        """Allocate a non-colliding request ID and register its future atomically."""
        for _ in range(allocator.span):
            req_id = allocator.next_id()
            if (node, req_id) not in self._pending:
                fut = self.register(node, req_id, controller)
                return req_id, fut
        raise ProtocolError(f"All {allocator.span} request IDs are currently in-flight for node {node!r}")

    def register(self, node: str, req_id: int, controller: str) -> asyncio.Future[RPCResponse]:
        if (node, req_id) in self._pending:
            raise ProtocolError(f"Request ID collision for ({node!r}, {req_id})")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[RPCResponse] = loop.create_future()
        self._pending[(node, req_id)] = (controller, fut)
        return fut

    def resolve(self, node: str, req_id: int, event_name: str, payload: Any) -> bool:
        entry = self._pending.pop((node, req_id), None)
        if entry is None:
            return False
        controller, fut = entry
        if not fut.done():
            fut.set_result(RPCResponse(controller=controller, req_id=req_id, event_name=event_name, payload=payload))
        return True

    def skip(self, node: str, req_id: int) -> bool:
        entry = self._pending.pop((node, req_id), None)
        if entry is None:
            return False
        controller, fut = entry
        if not fut.done():
            fut.set_result(RPCResponse(controller=controller, req_id=req_id, event_name="SkipEvent", payload=None))
        return True

    def cancel(self, node: str, req_id: int) -> None:
        entry = self._pending.pop((node, req_id), None)
        if entry is not None and not entry[1].done():
            entry[1].cancel()

    def reject(self, node: str, req_id: int, exc: Exception) -> str | None:
        """Fail a specific pending RPC future with `exc` and return its controller name."""
        entry = self._pending.pop((node, req_id), None)
        if entry is None:
            return None
        controller, fut = entry
        if isinstance(exc, RPCResponseError) and exc.controller is None:
            exc.controller = controller
        if not fut.done():
            fut.set_exception(exc)
        return controller

    def fail_node(self, node: str, exc: Exception | None = None) -> int:
        err = exc or ConnectionClosedError(f"Connection to {node} closed before RPC completed")
        keys = [k for k in self._pending if k[0] == node]
        for k in keys:
            _, fut = self._pending.pop(k)
            if not fut.done():
                fut.set_exception(err)
        return len(keys)

    def fail_all(self, exc: Exception | None = None) -> None:
        err = exc or ConnectionClosedError("All connections closed")
        for k in list(self._pending):
            _, fut = self._pending.pop(k)
            if not fut.done():
                fut.set_exception(err)
