"""Example: query verified Marketplace listings and Best Players leaderboards."""

import asyncio

from minesweeper_sdk import AuthConfig, ClientConfig, MinesweeperClient


async def main() -> None:
    cfg = ClientConfig(auth=AuthConfig(auto_authorize=True))
    async with MinesweeperClient(cfg) as client:
        trades = await client.marketplace.fetch_trades(limit=5)
        best = await client.leaderboards.fetch_best_players(limit=5)
        arena_best = await client.arena.fetch_arena_best_results(limit=5)
        print("Trades rows:", len(trades.rows) if trades else 0)
        print("Best players rows:", len(best.rows) if best else 0)
        print("Arena best rows:", len(arena_best.rows) if arena_best else 0)


if __name__ == "__main__":
    asyncio.run(main())
