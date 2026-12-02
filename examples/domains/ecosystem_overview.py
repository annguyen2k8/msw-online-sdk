"""Public read-only ecosystem overview example (no account credentials required).

Usage:
    python3 examples/domains/ecosystem_overview.py
"""

import asyncio

from minesweeper_sdk import MinesweeperClient, MinesweeperSDKError


async def main() -> None:
    async with MinesweeperClient() as client:
        try:
            await client.authorize()
            await client.connect_role("main")

            maint = await client.leaderboards.check_maintenance()
            online = await client.leaderboards.get_players_online_map()
            econ = await client.marketplace.get_economy_data()
            eq_q = await client.equipment.get_equipment_quality()
            champ_arena = await client.championship.get_champ_arena_data()
            champs = await client.championship.get_all_championships()
            events = await client.events_api.get_all_events()

            print(f"Maintenance scheduled: {maint.maintenance_time if maint else None}")
            if online:
                print(f"Players online: {online.count} across {len(online.countries)} countries")
            if econ:
                print(f"Market cap: {econ.market_cap} (yesterday: {econ.market_cap_yesterday})")
            if eq_q:
                print(f"Equipment quality tiers: {len(eq_q.eq_quality)}")
            if champ_arena:
                print(f"Championship arena active_id={champ_arena.active_arena_id}, level={champ_arena.level}")
            print(f"Championships count: {len(champs)}, Events count: {len(events)}")
        except MinesweeperSDKError as exc:
            print(f"Ecosystem query failed: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
