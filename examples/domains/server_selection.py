"""Server selection and safe failover example (no live auth required for probing)."""

import asyncio
import json

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig


async def main() -> None:
    cfg = ClientConfig(
        server_selection=ServerSelectionConfig(
            mode="preferred",
            preferred_server="chat1",
            probe_count=1,
            probe_timeout=5.0,
            probe_kind="http_ping",
        )
    )
    async with MinesweeperClient(cfg) as client:
        candidates = client.servers.list_candidates("chat")
        print("chat candidates:", [c.node_id for c in candidates])

        probes = await client.servers.probe("chat")
        print("chat probe results:")
        for r in probes:
            print(json.dumps({
                "server": r.node_id,
                "hostname": r.hostname,
                "probe_type": r.probe_kind,
                "ok": r.ok,
                "median_latency_ms": r.median_latency_ms,
                "failure_count": r.failure_count,
                "error": r.error,
            }, ensure_ascii=False))

        decision = client.server_selector.select_from_probes("chat", probes)
        print("decision:", decision.selected_node, decision.reason)

        main_result = await client.servers.failover("main")
        print("main failover:", main_result.switched, main_result.reason)


if __name__ == "__main__":
    asyncio.run(main())
