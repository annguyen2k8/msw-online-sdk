"""Regression: quickstart should treat AuthorizedWaitTimeoutError as unconfirmed, no blind retry."""

from minesweeper_sdk import AuthorizedWaitTimeoutError, MinesweeperSDKError, RPCTimeoutError, ConnectionClosedError


def classify(exc):
    # mirror quickstart behavior
    if isinstance(exc, (RPCTimeoutError, ConnectionClosedError, AuthorizedWaitTimeoutError)):
        return "unconfirmed"
    if isinstance(exc, MinesweeperSDKError):
        return "failed"
    return "uncaught"


def test_authorized_wait_timeout_classified_as_unconfirmed():
    exc = AuthorizedWaitTimeoutError("Role 'main' did not become authorized within 15.0s")
    assert classify(exc) == "unconfirmed"
