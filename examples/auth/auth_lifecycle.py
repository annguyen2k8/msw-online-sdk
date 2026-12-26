"""Example: guest initialization, WebSocket role connection, refresh, logout, and re-initialization."""

import asyncio

from minesweeper_sdk import AuthConfig, ClientConfig, MinesweeperClient


async def main() -> None:
    cfg = ClientConfig(auth=AuthConfig(device_id="demo001"))
    async with MinesweeperClient(cfg) as client:
        # Optional: set/select a game server preference before game-role operations.
        # This does not change auth endpoints and does not fabricate server-change RPCs.
        _ = client.server_selection_policy  # access to confirm selection stack is available
        info = await client.auth.initialize()
        print("Initialized:", info)

        await client.connect_role("main")
        print("Connected main:", client.connection_status.roles["main"])

        refreshed = await client.auth.refresh()
        print("Refreshed:", refreshed.active, "authenticated=", client.auth.is_authenticated)

        await client.auth.logout()
        print("After logout:", client.auth.get_session_info())

        reinit = await client.auth.initialize()
        print("Re-initialized:", reinit.active, "guest=", reinit.guest)


if __name__ == "__main__":
    asyncio.run(main())
