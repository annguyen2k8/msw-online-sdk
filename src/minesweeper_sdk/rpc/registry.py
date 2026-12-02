"""Controller registry backed by the 250-controller protocol catalog."""

from ..exceptions import UnknownControllerError
from ..models import ControllerMetadata


class ControllerRegistry:
    """In-memory index of discovered WebSocket RPC controllers."""

    def __init__(self, controllers: dict[str, ControllerMetadata]) -> None:
        self._controllers = dict(controllers)

    def __len__(self) -> int:
        return len(self._controllers)

    def get(self, name: str) -> ControllerMetadata:
        meta = self._controllers.get(name)
        if meta is None:
            raise UnknownControllerError(f"Unknown RPC controller: {name!r}")
        return meta

    def has(self, name: str) -> bool:
        return name in self._controllers

    def list_all(
        self,
        *,
        role: str | None = None,
        runtime_status: str | None = None,
        safe_only: bool = False,
        search: str | None = None,
    ) -> list[ControllerMetadata]:
        items = list(self._controllers.values())
        if role is not None:
            items = [c for c in items if c.role == role]
        if runtime_status is not None:
            items = [c for c in items if c.runtime_status == runtime_status]
        if safe_only:
            items = [c for c in items if c.is_safe_public]
        if search is not None:
            q = search.lower()
            items = [c for c in items if q in c.controller.lower()]
        return sorted(items, key=lambda c: c.controller)
