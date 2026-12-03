"""Regression tests for authenticated_quickstart exception handling."""

from __future__ import annotations

import asyncio

import pytest

import examples.auth.authenticated_quickstart as quickstart
from minesweeper_sdk import (
    AuthorizationError,
    MinesweeperSDKError,
    TransportError,
)


def test_quickstart_imports_transport_error() -> None:
    assert hasattr(quickstart, "TransportError")
    assert quickstart.TransportError is TransportError


@pytest.mark.asyncio
async def test_quickstart_does_not_mask_original_authorization_error(monkeypatch, capsys) -> None:
    class FakeAuth:
        is_authenticated = False

        async def restore_session(self, _path):
            raise AssertionError("not used")

        async def login(self, _u, _p, timeout=None):
            raise AuthorizationError("SignInWS login rejected (password:wrong_password)")

        async def complete_2fa(self, _code, timeout=None):
            raise AssertionError("not used")

        def get_pending_2fa_challenge(self):
            return None

        def get_pending_post_2fa_authorization(self):
            return None

        def get_session_info(self):
            class I:
                authenticated = False
            return I()

    class FakeClient:
        auth = FakeAuth()
        server_preference = "_best"
        selected_game_server = None
        resolved_game_instance = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def set_game_server(self, *_args, **_kwargs):
            class D:
                selected_node = None
                resolved_instance = None
                fallback_required = False
            return D()

    monkeypatch.setattr(quickstart, "MinesweeperClient", lambda *_a, **_k: FakeClient())

    async def fake_to_thread(fn, *args, **kwargs):
        if fn is input:
            return "user@example.com"
        return "pw"

    monkeypatch.setattr(quickstart.asyncio, "to_thread", fake_to_thread)
    monkeypatch.setattr("sys.argv", ["authenticated_quickstart.py"])

    await quickstart.main()
    out = capsys.readouterr().out
    assert "SignInWS login rejected" in out
    assert "NameError" not in out
