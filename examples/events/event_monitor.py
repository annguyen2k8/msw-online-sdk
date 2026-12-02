"""Passive real-time event monitor example (never sends state-changing requests).

Usage:
    python3 examples/events/event_monitor.py
"""

import asyncio

from minesweeper_sdk import MinesweeperClient, PushEvent


async def main() -> None:
    async with MinesweeperClient() as client:
        def on_any(event: PushEvent) -> None:
            print(
                f"[{event.domain}] {event.event_name} "
                f"(known={event.known}, category={event.category})"
            )

        unsub = client.events.subscribe_all(on_any)
        try:
            await client.authorize()
            await client.connect_role("main")
            await asyncio.sleep(1.0)
        finally:
            unsub()


if __name__ == "__main__":
    asyncio.run(main())
