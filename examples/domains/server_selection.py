"""Server selection and safe failover example (no live auth required for probing)."""

import asyncio

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig


async def main() -> None:
    cfg = ClientConfig(
        server_selection=ServerSelectionConfig(
            mode="preferred",
            preferred_server="chat1",
            probe_count=1,
            probe_timeout=2.0,
            probe_kind="http_ping",
        )
    )
    async with MinesweeperClient(cfg) as client:
        candidates = client.servers.list_candidates("chat")
        print("chat candidates:", [c.node_id for c in candidates])
        decision = await client.servers.select_best("chat")
        print("decision:", decision.selected_node, decision.reason)

        # Failover is safe/refusal-aware; identity-bound roles are refused.
        main_result = await client.servers.failover("main")
        print("main failover:", main_result.switched, main_result.reason)


if __name__ == "__main__":
    asyncio.run(main())
