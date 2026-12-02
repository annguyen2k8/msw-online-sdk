"""Example: fetch multiple public player profiles using get_player_profiles()."""

import asyncio

from minesweeper_sdk import AuthConfig, ClientConfig, MinesweeperClient


async def main() -> None:
    cfg = ClientConfig(auth=AuthConfig(auto_authorize=True))
    async with MinesweeperClient(cfg) as client:
        profiles = await client.get_player_profiles([5071, 336987], max_concurrency=2)
        for profile in profiles:
            print(profile.to_dict() if profile is not None else None)


if __name__ == "__main__":
    asyncio.run(main())
