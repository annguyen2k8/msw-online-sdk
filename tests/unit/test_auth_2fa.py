"""Unit tests for two-factor authentication (2FA) flow using SignInWS and User2faWS."""

import asyncio
import time
from typing import Any

import pytest

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    ClientConfig,
    MinesweeperClient,
    TwoFactorChallenge,
    TwoFactorRequiredError,
)


class _DummyHttpSession:
    closed = False


def _make_auth_manager(
    *,
    authorize_responses: list[dict[str, Any]],
    sign_in_payload: dict[str, Any],
    user_2fa_handler: Any,
):
    cfg = ClientConfig(auth=AuthConfig(device_id="test2fa"))
    client = MinesweeperClient(cfg)
    auth = client.auth

    auth_calls: list[str] = []
    disconnect_calls = 0
    user_change_calls = 0

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        auth_calls.append(session_token)
        if not authorize_responses:
            raise AuthorizationError("Simulated /authorize failure")
        resp = authorize_responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        return resp

    async def fake_sign_in(_username: str, _password: str) -> dict[str, Any]:
        return sign_in_payload

    async def fake_disconnect() -> None:
        nonlocal disconnect_calls
        disconnect_calls += 1

    def fake_user_change() -> None:
        nonlocal user_change_calls
        user_change_calls += 1

    auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=fake_sign_in,
        user_2fa_sender=user_2fa_handler,
        disconnect_all=fake_disconnect,
        on_user_change=fake_user_change,
    )
    return client, auth, auth_calls, lambda: disconnect_calls, lambda: user_change_calls


@pytest.mark.asyncio
async def test_2fa_login_complete_success() -> None:
    future_exp = int((time.time() + 300) * 1000)
    secret_challenge_token = "ch_secret_tok_abc123456789"
    secret_session = "sess_auth_secret_999"
    secret_ticket = "tkt_auth_secret_888"
    otp_code = "654321"

    sent_2fa: list[dict[str, Any]] = []

    async def fake_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        sent_2fa.append(payload)
        return {
            "credentials": {
                "session": secret_session,
                "sessionId": 42,
                "ticket": secret_ticket,
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, auth_calls, get_disconnects, get_user_changes = _make_auth_manager(
        authorize_responses=[
            {
                "ticket": "guest_tkt",
                "session": "guest_sess",
                "sessionId": 1,
                "userId": 100,
                "ticketExpiresAt": future_exp,
            },
            {
                "ticket": secret_ticket,
                "session": secret_session,
                "sessionId": 42,
                "userId": 777,
                "user": {"username": "player2fa"},
                "isPremium": True,
                "ticketExpiresAt": future_exp,
            },
        ],
        sign_in_payload={
            "auth": {
                "purpose": "login",
                "token": secret_challenge_token,
                "email": "p***@example.com",
                "stage": 1,
                "expiresAt": future_exp,
                "resendAt": future_exp - 240000,
            }
        },
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError) as exc_info:
        await auth.login("player2fa", "super_secret_pw")

    challenge = exc_info.value.challenge
    assert isinstance(challenge, TwoFactorChallenge)
    assert challenge.purpose == "login"
    assert challenge.email == "p***@example.com"
    assert challenge.stage == 1
    assert not challenge.is_expired
    assert not challenge.consumed

    # Secret redaction checks on challenge and exception
    assert secret_challenge_token not in repr(challenge)
    assert secret_challenge_token not in str(challenge)
    assert secret_challenge_token not in str(exc_info.value)

    info = await auth.complete_2fa(f" {otp_code} ")
    assert info.authenticated is True
    assert info.username == "player2fa"
    assert info.user_id == 777
    assert info.is_premium is True
    assert auth.is_authenticated is True
    assert sent_2fa == [{"action": "verify", "token": secret_challenge_token, "code": otp_code}]
    assert auth_calls == ["", secret_session]
    assert get_disconnects() == 1
    assert get_user_changes() == 2

    # No secrets in SessionInfo or repr(SessionState)
    assert secret_session not in repr(info)
    assert secret_ticket not in repr(info)
    assert secret_session not in repr(auth.state)
    assert secret_ticket not in repr(auth.state)
    await client.close()


@pytest.mark.asyncio
async def test_2fa_invalid_code_and_format_validation() -> None:
    future_exp = int((time.time() + 300) * 1000)
    calls = 0

    async def fake_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        if payload["code"] == "000000":
            return {"error": "Invalid verification code"}
        return {
            "credentials": {
                "session": "s_ok",
                "sessionId": 2,
                "ticket": "t_ok",
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "t_ok", "session": "s_ok", "sessionId": 2, "userId": 11, "user": {"username": "u"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_retry", "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")

    # Non-6-digit code rejected locally without RPC
    with pytest.raises(AuthorizationError):
        await auth.complete_2fa("12ab")
    assert calls == 0

    # Wrong 6-digit code rejected by server, challenge remains usable
    with pytest.raises(AuthorizationError, match="Invalid verification code"):
        await auth.complete_2fa("000000")
    assert calls == 1

    # Valid retry succeeds
    info = await auth.complete_2fa("123456")
    assert info.authenticated is True
    assert calls == 2
    await client.close()


@pytest.mark.asyncio
async def test_2fa_expired_and_consumed_challenge_rejected() -> None:
    past_exp = int((time.time() - 10) * 1000)
    future_exp = int((time.time() + 300) * 1000)
    calls = 0

    async def fake_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {
            "credentials": {
                "session": "s2",
                "sessionId": 9,
                "ticket": "t2",
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "t2", "session": "s2", "sessionId": 9, "userId": 20, "user": {"username": "u"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_exp", "expiresAt": past_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError) as exc_info:
        await auth.login("u", "pw")
    assert exc_info.value.challenge.is_expired

    with pytest.raises(AuthorizationError, match="expired"):
        await auth.complete_2fa("123456")
    assert calls == 0

    # Now test consumed challenge rejection
    valid_challenge = TwoFactorChallenge(purpose="login", expires_at_ms=future_exp, _token="tok_once")
    info = await auth.complete_2fa("123456", challenge=valid_challenge)
    assert info.authenticated is True
    assert valid_challenge.consumed is True

    with pytest.raises(AuthorizationError, match="already been consumed"):
        await auth.complete_2fa("123456", challenge=valid_challenge)
    await client.close()


@pytest.mark.asyncio
async def test_2fa_cancellation_and_reauthorize_failure_clear_state() -> None:
    future_exp = int((time.time() + 300) * 1000)

    async def cancelling_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        raise asyncio.CancelledError()

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_cancel", "expiresAt": future_exp}},
        user_2fa_handler=cancelling_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")

    with pytest.raises(asyncio.CancelledError):
        await auth.complete_2fa("123456")
    assert auth.is_authenticated is False
    assert auth.state.is_active is False
    assert auth._pending_2fa is None
    await client.close()

    # Re-authorize failure after credentials returned must also wipe state
    async def ok_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "credentials": {
                "session": "s_bad_auth",
                "sessionId": 5,
                "ticket": "t_bad_auth",
                "ticketExpiresAt": future_exp,
            }
        }

    client2, auth2, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            AuthorizationError("Simulated /authorize failure"),
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_fail_auth", "expiresAt": future_exp}},
        user_2fa_handler=ok_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth2.login("u", "pw")
    with pytest.raises(AuthorizationError, match="Simulated /authorize failure"):
        await auth2.complete_2fa("123456")
    assert auth2.state.is_active is False
    assert auth2.state._session_token is None
    assert auth2.state._ticket is None
    await client2.close()


@pytest.mark.asyncio
async def test_2fa_resend_and_concurrent_lock() -> None:
    future_exp = int((time.time() + 300) * 1000)
    actions: list[str] = []

    async def fake_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        actions.append(payload["action"])
        await asyncio.sleep(0.02)
        if payload["action"] == "resend":
            return {
                "auth": {
                    "purpose": "login",
                    "token": "tok_resent",
                    "email": "p***@example.com",
                    "stage": 1,
                    "expiresAt": future_exp,
                }
            }
        return {
            "credentials": {
                "session": "s_conc",
                "sessionId": 8,
                "ticket": "t_conc",
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "t_conc", "session": "s_conc", "sessionId": 8, "userId": 88, "user": {"username": "conc"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_init", "expiresAt": future_exp}},
        user_2fa_handler=fake_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("conc", "pw")

    updated = await auth.resend_2fa()
    assert updated.email == "p***@example.com"

    # Concurrent complete_2fa calls: first succeeds and consumes, second sees consumed
    results = await asyncio.gather(
        auth.complete_2fa("123456"),
        auth.complete_2fa("123456"),
        return_exceptions=True,
    )
    successes = [r for r in results if not isinstance(r, BaseException)]
    failures = [r for r in results if isinstance(r, AuthorizationError)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert actions == ["resend", "verify"]
    await client.close()


@pytest.mark.asyncio
async def test_2fa_reconnects_when_main_socket_closes_after_signin() -> None:
    """If main socket drops or loses authorization after SignInWS, User2faWS reconnects without losing challenge."""
    from minesweeper_sdk.exceptions import ConnectionClosedError, RPCTimeoutError

    future_exp = int((time.time() + 300) * 1000)
    cfg = ClientConfig(auth=AuthConfig(device_id="rec2fa1"))
    client = MinesweeperClient(cfg)

    connect_calls = 0
    sent_wires: list[list[Any]] = []
    auth_calls: list[str] = []

    class _FakeTransport:
        def __init__(self, connected: bool = True) -> None:
            self.connected = connected
            self.reconnect_attempts = 0

        async def send_event(self, _ev: str, wire: list[Any]) -> None:
            sent_wires.append(wire)
            controller, payload, req_id, _ = wire
            if controller == "SignInWS":
                client.rpc.tracker.resolve(
                    "main5",
                    req_id,
                    "ApiEvent",
                    {
                        "auth": {
                            "purpose": "login",
                            "token": "tok_preserve_123",
                            "email": "u***@example.com",
                            "stage": 1,
                            "expiresAt": future_exp,
                        }
                    },
                )
            elif controller == "User2faWS":
                client.rpc.tracker.resolve(
                    "main5",
                    req_id,
                    "ApiEvent",
                    {
                        "credentials": {
                            "session": "sess_after_rec",
                            "sessionId": 77,
                            "ticket": "tkt_after_rec",
                            "ticketExpiresAt": future_exp,
                        }
                    },
                )

        async def close(self) -> None:
            self.connected = False

    class _FakeConn:
        def __init__(self) -> None:
            self.role = "main"
            self.node = "main5"
            self.authorized = True
            self.transport = _FakeTransport(True)

        async def close(self) -> None:
            self.authorized = False
            await self.transport.close()

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        auth_calls.append(session_token)
        if session_token == "sess_after_rec":
            return {
                "ticket": "tkt_after_rec",
                "session": "sess_after_rec",
                "sessionId": 77,
                "userId": 14,
                "user": {"username": "reconnected_user"},
                "ticketExpiresAt": future_exp,
            }
        return {
            "ticket": "guest_tkt",
            "session": "guest_sess",
            "sessionId": 1,
            "userId": 14,  # 1 + (14 % 10) == main5
            "ticketExpiresAt": future_exp,
        }

    async def fake_connect_role(role: str = "main", *, node: str | None = None) -> None:
        nonlocal connect_calls
        connect_calls += 1
        conn = _FakeConn()
        client.roles._connections[role] = conn  # type: ignore[assignment]

    client.auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    client.connect_role = fake_connect_role  # type: ignore[method-assign]

    with pytest.raises(TwoFactorRequiredError) as exc_info:
        await client.auth.login("reconnected_user", "pw")
    assert connect_calls == 1

    # Simulate main5 dropping immediately after SignInWS returned 2FA challenge
    main_conn = client.roles.get_connection("main")
    assert main_conn is not None
    main_conn.transport.connected = False  # type: ignore[attr-defined]
    main_conn.authorized = False

    info = await client.auth.complete_2fa("123456")
    assert connect_calls == 2
    assert info.authenticated is True
    assert info.username == "reconnected_user"
    assert sent_wires[1][0] == "User2faWS"
    assert sent_wires[1][1] == {"action": "verify", "token": "tok_preserve_123", "code": "123456"}
    assert auth_calls == ["", "sess_after_rec"]
    assert exc_info.value.challenge.consumed is True
    await client.close()


@pytest.mark.asyncio
async def test_2fa_no_auto_retry_on_disconnect_or_timeout() -> None:
    """ConnectionClosedError or RPCTimeoutError during User2faWS must NOT auto-resubmit OTP."""
    from minesweeper_sdk.exceptions import ConnectionClosedError, RPCTimeoutError

    future_exp = int((time.time() + 300) * 1000)
    attempts = 0

    async def dropping_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal attempts
        attempts += 1
        raise ConnectionClosedError("Connection to main5 closed before RPC completed")

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_drop", "expiresAt": future_exp}},
        user_2fa_handler=dropping_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    pending = auth.get_pending_2fa_challenge()
    assert pending is not None
    assert not pending.consumed

    with pytest.raises(ConnectionClosedError, match="main5"):
        await auth.complete_2fa("123456")
    assert attempts == 1
    assert auth.is_authenticated is False
    # Recovery state: pending challenge preserved (no auto-consume/clear)
    pending_after = auth.get_pending_2fa_challenge()
    assert pending_after is not None
    assert pending_after.purpose == "login"
    assert not pending_after.consumed
    # No secret leakage in repr
    assert "tok_drop" not in repr(pending_after)
    await client.close()

    # Now verify RPCTimeoutError is raised without auto-resubmission
    timeout_attempts = 0

    async def timeout_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal timeout_attempts
        timeout_attempts += 1
        raise RPCTimeoutError("User2faWS timed out")

    client2, auth2, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_to", "expiresAt": future_exp}},
        user_2fa_handler=timeout_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth2.login("u", "pw")
    pending2 = auth2.get_pending_2fa_challenge()
    assert pending2 is not None

    with pytest.raises(RPCTimeoutError):
        await auth2.complete_2fa("123456")
    assert timeout_attempts == 1
    assert auth2.is_authenticated is False
    # Pending challenge still present after timeout (ambiguous) for manual recovery
    pending2_after = auth2.get_pending_2fa_challenge()
    assert pending2_after is not None
    assert pending2_after.purpose == "login"
    assert "tok_to" not in repr(pending2_after)
    await client2.close()

@pytest.mark.asyncio
async def test_2fa_timeout_preserves_challenge_and_allows_same_client_recovery() -> None:
    """RPCTimeoutError on verify is ambiguous: preserve pending challenge and allow retry in same client."""
    from minesweeper_sdk.exceptions import RPCTimeoutError

    future_exp = int((time.time() + 300) * 1000)
    secret_challenge_token = "tok_timeout_recover_abc"
    secret_session = "sess_timeout_recover"
    secret_ticket = "tkt_timeout_recover"
    otp_code = "654321"
    calls: list[dict[str, Any]] = []

    async def flaky_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(dict(payload))
        if len(calls) == 1:
            raise RPCTimeoutError("User2faWS timed out before server confirmation")
        return {
            "credentials": {
                "session": secret_session,
                "sessionId": 88,
                "ticket": secret_ticket,
                "ticketExpiresAt": future_exp,
            }
        }

    client, auth, auth_calls, get_disconnects, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "guest_tkt", "session": "guest_sess", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": secret_ticket, "session": secret_session, "sessionId": 88, "userId": 77, "user": {"username": "recover"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": secret_challenge_token, "email": "r***@example.com", "stage": 1, "expiresAt": future_exp}},
        user_2fa_handler=flaky_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("recover", "pw")
    pending = auth.get_pending_2fa_challenge()
    assert pending is not None
    assert pending.to_safe_dict()["purpose"] == "login"
    assert "tok_timeout_recover_abc" not in repr(pending)

    with pytest.raises(RPCTimeoutError):
        await auth.complete_2fa(otp_code)

    # Ambiguous outcome: no auto-resubmit, challenge remains available in same process/client.
    assert len(calls) == 1
    assert not client.auth.is_authenticated
    pending_after = auth.get_pending_2fa_challenge()
    assert pending_after is not None
    assert pending_after.purpose == "login"
    assert not pending_after.consumed
    assert secret_challenge_token not in str(pending_after)
    assert secret_challenge_token not in repr(client.auth.state)

    # Manual recovery in same client/process, same challenge, same OTP (operator decision).
    info = await auth.complete_2fa(otp_code)
    assert info.authenticated is True
    assert info.username == "recover"
    assert auth.get_pending_2fa_challenge() is None
    assert len(calls) == 2
    assert calls[0] == {"action": "verify", "token": secret_challenge_token, "code": otp_code}
    assert calls[1] == {"action": "verify", "token": secret_challenge_token, "code": otp_code}
    assert auth_calls == ["", secret_session]
    assert get_disconnects() == 1
    assert secret_session not in repr(info)
    assert secret_ticket not in repr(info)
    await client.close()


@pytest.mark.asyncio
async def test_2fa_connection_closed_preserves_challenge_and_allows_recovery() -> None:
    """ConnectionClosedError on verify is ambiguous: preserve challenge, allow same-client recovery."""
    from minesweeper_sdk.exceptions import ConnectionClosedError

    future_exp = int((time.time() + 300) * 1000)
    secret_challenge_token = "tok_closed_recover_abc"
    calls: list[dict[str, Any]] = []

    async def flaky_2fa(payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(dict(payload))
        if len(calls) == 1:
            raise ConnectionClosedError("Connection closed before verify confirmation")
        return {"credentials": {"session": "srec", "sessionId": 9, "ticket": "trec", "ticketExpiresAt": future_exp}}

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "trec", "session": "srec", "sessionId": 9, "userId": 11, "user": {"username": "u"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": secret_challenge_token, "expiresAt": future_exp}},
        user_2fa_handler=flaky_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    with pytest.raises(ConnectionClosedError):
        await auth.complete_2fa("123456")

    pending = auth.get_pending_2fa_challenge()
    assert pending is not None
    assert not pending.consumed
    assert len(calls) == 1

    info = await auth.complete_2fa("123456")
    assert info.authenticated is True
    assert len(calls) == 2
    assert auth.get_pending_2fa_challenge() is None
    await client.close()


@pytest.mark.asyncio
async def test_2fa_timeout_does_not_leak_otp_or_token() -> None:
    from minesweeper_sdk.exceptions import RPCTimeoutError

    future_exp = int((time.time() + 300) * 1000)
    secret_token = "tok_secret_should_not_leak"
    otp = "987654"

    async def timeout_2fa(_payload: dict[str, Any]) -> dict[str, Any]:
        raise RPCTimeoutError("User2faWS timed out after 0.01s")

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": secret_token, "expiresAt": future_exp}},
        user_2fa_handler=timeout_2fa,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")

    with pytest.raises(RPCTimeoutError) as exc_info:
        await auth.complete_2fa(otp)

    err = str(exc_info.value)
    assert otp not in err
    assert secret_token not in err
    assert secret_token not in repr(exc_info.value)
    pending = auth.get_pending_2fa_challenge()
    assert pending is not None
    assert otp not in repr(pending)
    assert secret_token not in repr(pending)
    await client.close()


@pytest.mark.asyncio
async def test_2fa_per_call_timeout_passed_to_sender_and_transport_error_preserves_challenge() -> None:
    from minesweeper_sdk.exceptions import TransportError

    future_exp = int((time.time() + 300) * 1000)
    seen: list[dict[str, Any]] = []

    async def sender(payload: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
        seen.append({"payload": payload, "timeout": timeout})
        if payload["action"] == "verify" and len(seen) == 1:
            raise TransportError("transient transport error")
        if payload["action"] == "verify":
            return {"credentials": {"session": "sok", "sessionId": 2, "ticket": "tok", "ticketExpiresAt": future_exp}}
        return {"auth": {"purpose": "login", "token": "tok_resend2", "email": "x***@e.com", "stage": 1, "expiresAt": future_exp}}

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "tok", "session": "sok", "sessionId": 2, "userId": 10, "user": {"username": "u"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_v", "expiresAt": future_exp}},
        user_2fa_handler=sender,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")

    with pytest.raises(TransportError):
        await auth.complete_2fa("123456", timeout=0.25)
    assert auth.get_pending_2fa_challenge() is not None
    assert seen[0]["timeout"] == 0.25

    resend = await auth.resend_2fa(timeout=1.5)
    assert resend.purpose == "login"
    assert seen[1]["timeout"] == 1.5
    assert seen[1]["payload"]["action"] == "resend"

    info = await auth.complete_2fa("123456", timeout=2.0)
    assert info.authenticated is True
    assert seen[2]["timeout"] == 2.0
    await client.close()


@pytest.mark.asyncio
async def test_2fa_legacy_sender_without_timeout_kwarg_is_supported() -> None:
    future_exp = int((time.time() + 300) * 1000)

    async def legacy_sender(payload: dict[str, Any]) -> dict[str, Any]:
        if payload["action"] == "resend":
            return {"auth": {"purpose": "login", "token": "tok_legacy2", "email": "l***@e.com", "stage": 1, "expiresAt": future_exp}}
        return {"credentials": {"session": "sleg", "sessionId": 3, "ticket": "tleg", "ticketExpiresAt": future_exp}}

    client, auth, _, _, _ = _make_auth_manager(
        authorize_responses=[
            {"ticket": "gt", "session": "gs", "sessionId": 1, "userId": 10, "ticketExpiresAt": future_exp},
            {"ticket": "tleg", "session": "sleg", "sessionId": 3, "userId": 10, "user": {"username": "u"}, "ticketExpiresAt": future_exp},
        ],
        sign_in_payload={"auth": {"purpose": "login", "token": "tok_legacy", "expiresAt": future_exp}},
        user_2fa_handler=legacy_sender,
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "pw")
    updated = await auth.resend_2fa(timeout=5.0)  # should be tolerated for legacy sender
    assert updated.purpose == "login"
    info = await auth.complete_2fa("123456", timeout=5.0)
    assert info.authenticated is True
    await client.close()


@pytest.mark.asyncio
async def test_client_auth_rpc_uses_configured_timeout_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    from minesweeper_sdk import ClientConfig, MinesweeperClient
    from minesweeper_sdk.exceptions import RPCTimeoutError

    cfg = ClientConfig(request_timeout=0.01)
    client = MinesweeperClient(cfg)

    class _FakeTransport:
        connected = True
        reconnect_attempts = 0

        async def send_event(self, _ev: str, _wire: list[Any]) -> None:
            return None

    class _FakeConn:
        role = "main"
        node = "main1"
        authorized = True
        transport = _FakeTransport()

        async def close(self) -> None:
            return None

    async def fake_connect_role(role: str = "main", *, node: str | None = None) -> None:
        client.roles._connections[role] = _FakeConn()  # type: ignore[assignment]

    client.connect_role = fake_connect_role  # type: ignore[method-assign]
    await client.connect_role("main")

    with pytest.raises(RPCTimeoutError, match="timed out after 0.01s"):
        await client._send_user_2fa_rpc({"action": "verify", "token": "t", "code": "123456"})

    # Override should take precedence
    with pytest.raises(RPCTimeoutError, match="timed out after 0.02s"):
        await client._send_user_2fa_rpc({"action": "verify", "token": "t", "code": "123456"}, timeout=0.02)
    await client.close()
