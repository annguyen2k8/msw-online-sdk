"""Example: search for players and look up the first player's public profile."""

import asyncio

from minesweeper_sdk import AuthConfig, ClientConfig, MinesweeperClient


async def main() -> None:
    cfg = ClientConfig(auth=AuthConfig(auto_authorize=True))
    async with MinesweeperClient(cfg) as client:
        players = await client.search_players("alex", limit=5)
        if players:
            profile = await client.get_player_profile(players[0].id)
            print(profile)


if __name__ == "__main__":
    asyncio.run(main())
