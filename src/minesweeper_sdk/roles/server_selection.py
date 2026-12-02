"""Legacy import shim.

v1 RoleFailoverManager/FailoverResult were removed in server-selection redesign.
Role endpoint resolution and selection are now in minesweeper_sdk.server_selection.
"""

from ..exceptions import ConfigError


class FailoverResult:  # pragma: no cover - compatibility guard
    def __init__(self, *args: object, **kwargs: object) -> None:
        raise ConfigError(
            "FailoverResult from v1 was removed. Use client.set_game_server()/"
            "reinitialize_server_context() and ServerSelectionDecision for controlled reinit."
        )


class RoleFailoverManager:  # pragma: no cover - compatibility guard
    def __init__(self, *args: object, **kwargs: object) -> None:
        raise ConfigError(
            "RoleFailoverManager v1 was removed. Use RoleEndpointResolver and "
            "ServerSelectionPolicy; do not auto-failover identity-bound roles."
        )
