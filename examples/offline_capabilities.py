"""Offline example demonstrating MinesweeperClient without network or credentials."""

import asyncio

from minesweeper_sdk import MinesweeperClient


async def main() -> None:
    async with MinesweeperClient() as client:
        print("Capabilities:", client.capabilities)
        print("Connection status:", client.connection_status)
        ranks = client.get_controller("GetRanksTableWS")
        print("Sample controller:", ranks.controller, "role=", ranks.role, "status=", ranks.runtime_status)


if __name__ == "__main__":
    asyncio.run(main())
