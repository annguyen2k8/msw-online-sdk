"""Real-time typed event subscription and unknown-event handling example.

Usage:
    python3 examples/events/realtime_events.py
"""

import asyncio

from minesweeper_sdk import MinesweeperClient, PushEvent


async def main() -> None:
    async with MinesweeperClient() as client:
        unsub_all = client.events.subscribe_all(
            lambda ev: print(f"[event] {ev.event_name} known={ev.known} category={ev.category}")
        )
        unsub_unk = client.events.subscribe_unknown(
            lambda name, _payload: print(f"[unknown] {name}")
        )

        def on_auth(ev: PushEvent) -> None:
            print(f"[authorized] {ev.to_dict()}")

        unsub_auth = client.events.subscribe_typed("authorized", on_auth)

        await client.authorize()
        await client.connect_role("main")
        await asyncio.sleep(0.5)

        unsub_auth()
        unsub_unk()
        unsub_all()


if __name__ == "__main__":
    asyncio.run(main())
