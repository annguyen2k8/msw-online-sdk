"""Opt-in live authentication test using operator-provided environment credentials.

Never hardcode credentials. Set MSW_TEST_USERNAME and MSW_TEST_PASSWORD
in the environment to run against a user-owned test account.
"""

import os

import pytest

from minesweeper_sdk import AuthConfig, ClientConfig, MinesweeperClient

_USER = os.environ.get("MSW_TEST_USERNAME")
_PASS = os.environ.get("MSW_TEST_PASSWORD")


@pytest.mark.skipif(not (_USER and _PASS), reason="MSW_TEST_USERNAME and MSW_TEST_PASSWORD not set")
@pytest.mark.asyncio
async def test_live_operator_account_login_refresh_and_logout():
    assert _USER is not None and _PASS is not None
    cfg = ClientConfig(auth=AuthConfig(device_id="live001"))
    async with MinesweeperClient(cfg) as client:
        guest = await client.auth.initialize()
        assert guest.active is True and guest.guest is True

        authed = await client.auth.login(_USER, _PASS)
        assert authed.active is True and authed.authenticated is True

        refreshed = await client.auth.refresh()
        assert refreshed.authenticated is True

        await client.auth.logout()
        assert client.auth.get_session_info().active is False
