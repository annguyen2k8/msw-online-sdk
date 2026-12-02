"""Exception hierarchy for minesweeper_sdk."""

from typing import Any


class MinesweeperSDKError(Exception):
    """Base exception for all Minesweeper SDK errors."""


class ConfigError(MinesweeperSDKError):
    """Raised when SDK configuration is invalid."""


class TransportError(MinesweeperSDKError):
    """Raised on HTTP or WebSocket transport failures."""


class ConnectionClosedError(TransportError):
    """Raised when a WebSocket connection closes unexpectedly."""


class ProtocolError(MinesweeperSDKError):
    """Raised on malformed Engine.IO or Socket.IO frames."""


class AuthorizationError(MinesweeperSDKError):
    """Raised when HTTP /authorize or Socket.IO authorization fails."""


class SessionExpiredError(AuthorizationError):
    """Raised when the session is closed, invalid, or revoked."""


class TwoFactorRequiredError(AuthorizationError):
    """Raised when login requires completing a two-factor authentication challenge."""

    def __init__(self, message: str, challenge: Any = None) -> None:
        super().__init__(message)
        self.challenge = challenge


class ValidationError(MinesweeperSDKError):
    """Raised when request or schema validation fails."""


class UnknownControllerError(MinesweeperSDKError):
    """Raised when an unknown RPC controller name is referenced."""


class UnsafeControllerError(MinesweeperSDKError):
    """Raised when attempting to invoke a restricted/admin/destructive controller."""


class RPCTimeoutError(MinesweeperSDKError):
    """Raised when an RPC request does not receive a response before timeout."""


class AuthorizedWaitTimeoutError(MinesweeperSDKError):
    """Raised when a role connection does not become authorized before connect timeout.

    This is distinct from RPCTimeoutError: no application RPC request/response timeout
    is implied, only that the Socket.IO authorized handshake stage did not complete.
    """


class ServerRPCError(MinesweeperSDKError):
    """Raised when the server emits a server_error event."""


class RPCResponseError(ServerRPCError):
    """Raised when a correlated RPC response carries a server error or unhandled handler."""

    def __init__(
        self,
        message: str,
        *,
        controller: str | None = None,
        handler_name: str | None = None,
        req_id: int | None = None,
    ) -> None:
        super().__init__(message)
        self.controller = controller
        self.handler_name = handler_name
        self.req_id = req_id


class StreamOverflowError(MinesweeperSDKError):
    """Raised when an event stream queue overflows under overflow_policy='raise'."""
