"""CLI error types, exit codes, and exception mapping."""

from __future__ import annotations

from typing import Any

from ..exceptions import (
    AuthorizationError,
    ConfigError,
    MinesweeperSDKError,
    SessionExpiredError,
    TwoFactorRequiredError,
    UnknownControllerError,
    ValidationError,
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_NOT_FOUND = 5
EXIT_INTERRUPTED = 130


class CLIError(MinesweeperSDKError):
    """CLI-facing error with stable exit code and safe message."""

    def __init__(self, message: str, *, exit_code: int = EXIT_ERROR, error_code: str = "error") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.error_code = error_code


def map_exception(exc: BaseException) -> tuple[str, str, int, dict[str, Any] | None]:
    if isinstance(exc, CLIError):
        return str(exc), exc.error_code, exc.exit_code, None
    if isinstance(exc, SessionExpiredError):
        return str(exc), "session_expired", EXIT_AUTH, None
    if isinstance(exc, AuthorizationError):
        return str(exc), "authorization_error", EXIT_AUTH, None
    if isinstance(exc, TwoFactorRequiredError):
        return "Two-factor authentication required", "two_factor_required", EXIT_AUTH, {
            "purpose": getattr(exc.challenge, "purpose", None),
            "has_challenge": exc.challenge is not None,
        }
    if isinstance(exc, (ConfigError, ValidationError, ValueError)):
        return str(exc), "invalid_input", EXIT_USAGE, None
    if isinstance(exc, (FileNotFoundError, UnknownControllerError)):
        return str(exc), "not_found", EXIT_NOT_FOUND, None
    if isinstance(exc, MinesweeperSDKError):
        # Network/transport/protocol errors fall here unless more specific.
        name = exc.__class__.__name__
        code = "network_error" if "Transport" in name or "Connection" in name or "Timeout" in name else "sdk_error"
        exit_code = EXIT_NETWORK if code == "network_error" else EXIT_ERROR
        return str(exc), code, exit_code, {"type": name}
    return str(exc) or exc.__class__.__name__, "unexpected_error", EXIT_ERROR, {"type": exc.__class__.__name__}
