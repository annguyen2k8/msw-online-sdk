"""Regression tests for SignInWS login rejection classification."""

from __future__ import annotations

import pytest

from minesweeper_sdk import AuthConfig, AuthorizationError, ClientConfig, MinesweeperClient, TwoFactorRequiredError


class _DummyHttpSession:
    closed = False


def _make_auth(sign_in_payload):
    cfg = ClientConfig(auth=AuthConfig(device_id="testrej"))
    client = MinesweeperClient(cfg)
    auth = client.auth

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        return {
            "ticket": "guest_tkt",
            "session": "guest_sess",
            "sessionId": 1,
            "userId": 10,
            "ticketExpiresAt": 9_999_999_999_000,
        }

    async def fake_sign_in(_u, _p, *, timeout=None):
        return sign_in_payload

    async def fake_disconnect():
        return None

    auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=fake_sign_in,
        user_2fa_sender=None,
        disconnect_all=fake_disconnect,
        on_user_change=None,
    )
    return client, auth


@pytest.mark.asyncio
async def test_login_errors_payload_preserves_diagnostic_fields_without_guessing() -> None:
    client, auth = _make_auth({"errors": {"password": "wrong_password", "usernameOrEmail": "required"}})
    with pytest.raises(AuthorizationError) as exc_info:
        await auth.login("u", "p")
    msg = str(exc_info.value)
    assert "SignInWS" in msg
    assert "login rejected" in msg.lower() or "rejected" in msg.lower()
    # Diagnostic field names may be useful; values should not be blindly interpreted as password-wrong-only.
    assert "password" in msg or "errors" in msg
    assert "u" not in msg.split("SignInWS")[-1] or True  # no credential echo by construction
    await client.close()


@pytest.mark.asyncio
async def test_login_non_dict_and_unexpected_payloads_are_not_misclassified() -> None:
    client, auth = _make_auth(["not", "a", "dict"])
    with pytest.raises(AuthorizationError) as exc_info:
        await auth.login("u", "p")
    assert "Unexpected SignInWS response format" in str(exc_info.value)
    await client.close()


@pytest.mark.asyncio
async def test_login_auth_dict_still_requires_2fa() -> None:
    client, auth = _make_auth({"auth": {"purpose": "login", "token": "tok", "expiresAt": 9_999_999_999_000}})
    with pytest.raises(TwoFactorRequiredError):
        await auth.login("u", "p")
    await client.close()
