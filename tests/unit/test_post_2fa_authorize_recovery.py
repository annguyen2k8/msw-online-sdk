"""Regression tests for post-2FA HTTP authorize timeout/recovery semantics."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    ClientConfig,
    MinesweeperClient,
    TransportError,
    TwoFactorRequiredError,
)


class _DummyHttpSession:
    closed = False


def _make_client(
    *,
    authorize_responses: list[Any],
    sign_in_payload: dict[str, Any],
    user_2fa_handler: Any,
):
    cfg = ClientConfig(auth=AuthConfig(device_id="recov01"))
    client = MinesweeperClient(cfg)
    auth = client.auth

    auth_calls: list[dict[str, Any]] = []
    disconnect_calls = 0

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        auth_calls.append({"session_token": session_token, "device_id": device_id, "fingerprint": fingerprint})
        resp = authorize_responses.pop(0)
        if isinstance(resp, BaseException):
            raise resp
        return resp

    async def fake_sign_in(_username: str, _password: str, *, timeout: float | None = None) -> dict[str, Any]:
        return sign_in_payload

    async def fake_disconnect() -> None:
        nonlocal disconnect_calls
        disconnect_calls += 1

    auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=fake_sign_in,
        user_2fa_sender=user_2fa_handler,
        disconnect_all=fake_disconnect,
        on_user_change=None,
    )
    return client, auth, auth_calls, lambda: disconnect_calls


@pytest.mark.asyncio
async def test_http_authorize_timeout_normalized_to_transport_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import aiohttp
    from minesweeper_sdk.transport.http import HttpBootstrapClient

    client = HttpBootstrapClient(base_url="https://example.test", user_agent="ua", timeout=0.01)

    class _FakeRespCtx:
        async def __aenter__(self):
            raise asyncio.TimeoutError()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _FakeSession:
        def get(self, *args, **kwargs):
            return _FakeRespCtx()

    with pytest.raises(TransportError) as exc_info:
        await client.authorize(_FakeSession(), session_token="s", device_id="dev0001", fingerprint="fp")  # type: ignore[arg-type]

    assert isinstance(exc_info.value.__cause__, asyncio.TimeoutError)
    msg = str(exc_info.value)
    assert "s" not in msg and "dev0001" not in msg and "fp" not in msg
    assert "/authorize" in msg or "authorize" in msg.lower()


@pytest.mark.asyncio
async def test_http_authorize_cancelled_error_propagates() -> None:
    from minesweeper_sdk.transport.http import HttpBootstrapClient

    client = HttpBootstrapClient(base_url="https://example.test", user_agent="ua", timeout=0.01)

    class _FakeRespCtx:
        async def __aenter__(self):
            raise asyncio.CancelledError()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _FakeSession:
        def get(self, *args, **kwargs):
            return _FakeRespCtx()

    with pytest.raises(asyncio.CancelledError):
        await client.authorize(_FakeSession(), session_token="s", device_id="dev0001", fingerprint="fp")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_post_2fa_authorize_timeout_preserves_recoverable_state_without_fake_success(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    future_exp = 2_000_000_000_000
    secret_session = "sess_post2fa_secret"
    secret_ticket = "tkt_post2fa_secret"
    otp_code = "123456"
    user2fa_calls = 0

    async def fake_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal user2fa_calls
        user2fa_calls += 1
        return {
            "credentials": {
                "session": secret_session,
                "sessionId": 42,
                "ticket": secret_ticket,
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, auth_calls, get_disconnects = _make_client(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            asyncio.TimeoutError(),  # post-2FA /authorize
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_2fa", "email": "u***@e.com", "stage": 1, "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")

    with pytest.raises((TransportError, asyncio.TimeoutError)) as exc_info:
        await auth.complete_2fa(otp_code)

    # Must not report fake success
    assert auth.is_authenticated is False
    assert auth.get_session_info().authenticated is False
    assert user2fa_calls == 1  # no OTP/User2faWS resubmission

    # Recovery state should be explicit and in-memory only
    pending = auth.get_pending_post_2fa_authorization()
    assert pending is not None
    assert pending.get("pending") is True
    assert pending.get("source") == "2fa"
    assert "session" not in str(pending).lower() or "sess_post2fa_secret" not in str(pending)
    assert secret_session not in repr(auth.state)
    assert secret_ticket not in repr(auth.state)

    # No secrets leaked in logs
    for rec in caplog.records:
        msg = rec.getMessage()
        assert secret_session not in msg
        assert secret_ticket not in msg
        assert otp_code not in msg

    # Original exception should be chained when normalized
    if isinstance(exc_info.value, TransportError):
        assert isinstance(exc_info.value.__cause__, asyncio.TimeoutError)

    await client.close()


@pytest.mark.asyncio
async def test_retry_post_2fa_authorization_calls_only_http_authorize() -> None:
    future_exp = 2_000_000_000_000
    secret_session = "sess_retry_secret"
    secret_ticket = "tkt_retry_secret"
    user2fa_calls = 0

    async def fake_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal user2fa_calls
        user2fa_calls += 1
        return {
            "credentials": {
                "session": secret_session,
                "sessionId": 42,
                "ticket": secret_ticket,
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, auth_calls, get_disconnects = _make_client(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            asyncio.TimeoutError(),  # post-2FA authorize fails
            {"ticket": secret_ticket, "session": secret_session, "sessionId": 42, "userId": 777, "user": {"username": "u2fa"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_2fa", "email": "u***@e.com", "stage": 1, "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u2fa", "pw")
    with pytest.raises((TransportError, asyncio.TimeoutError)):
        await auth.complete_2fa("123456")

    assert user2fa_calls == 1
    assert get_disconnects() == 1  # disconnect before post-2FA authorize attempt
    pending = auth.get_pending_post_2fa_authorization()
    assert pending is not None

    info = await auth.retry_post_2fa_authorization()
    assert info.authenticated is True
    assert info.username == "u2fa"
    assert user2fa_calls == 1  # no User2faWS resend/submit
    assert len(auth_calls) == 3  # guest authorize, failed post-2fa authorize, retry authorize
    assert auth.get_pending_post_2fa_authorization() is None
    await client.close()


@pytest.mark.asyncio
async def test_retry_post_2fa_authorization_failure_keeps_safe_state() -> None:
    future_exp = 2_000_000_000_000

    async def fake_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        return {"credentials": {"session": "s1", "sessionId": 42, "ticket": "t1", "ticketExpiresAt": future_exp}}

    client, auth, _, _ = _make_client(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            asyncio.TimeoutError(),
            TransportError("authorize failed again"),
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_2fa", "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    with pytest.raises((TransportError, asyncio.TimeoutError)):
        await auth.complete_2fa("123456")

    with pytest.raises(TransportError):
        await auth.retry_post_2fa_authorization()

    assert auth.is_authenticated is False
    assert auth.get_pending_post_2fa_authorization() is not None
    await client.close()


@pytest.mark.asyncio
async def test_client_close_cleans_pending_post_2fa_state() -> None:
    future_exp = 2_000_000_000_000

    async def fake_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        return {"credentials": {"session": "s1", "sessionId": 42, "ticket": "t1", "ticketExpiresAt": future_exp}}

    client, auth, _, _ = _make_client(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            asyncio.TimeoutError(),
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_2fa", "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    with pytest.raises((TransportError, asyncio.TimeoutError)):
        await auth.complete_2fa("123456")
    assert auth.get_pending_post_2fa_authorization() is not None

    await client.close()
    assert auth.get_pending_post_2fa_authorization() is None
    assert auth.is_authenticated is False


@pytest.mark.asyncio
async def test_post_2fa_authorize_cancelled_preserves_recoverable_state_and_propagates() -> None:
    future_exp = 2_000_000_000_000

    async def fake_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        return {"credentials": {"session": "s1", "sessionId": 42, "ticket": "t1", "ticketExpiresAt": future_exp}}

    client, auth, _, _ = _make_client(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            asyncio.CancelledError(),
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_2fa", "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    with pytest.raises(asyncio.CancelledError):
        await auth.complete_2fa("123456")

    assert auth.is_authenticated is False
    pending = auth.get_pending_post_2fa_authorization()
    assert pending is not None
    assert pending.get("reason") == "authorize_cancelled"
    await client.close()
