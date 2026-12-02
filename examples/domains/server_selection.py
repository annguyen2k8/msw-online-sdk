"""Server selection redesign example (no live auth required for probing/catalog)."""

import asyncio
import json

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig


async def main() -> None:
    cfg = ClientConfig(
        server_selection=ServerSelectionConfig(
            mode="auto",              # auto == best
            probe_kind="http_ping",   # frontend-observed default
            probe_timeout=6.0,
        )
    )
    async with MinesweeperClient(cfg) as client:
        servers = client.servers.list_game_servers()
        print("selectable game servers:", len(servers))
        for s in servers[:5]:
            print(json.dumps({"id": s.node_id, "name": s.name, "continent": s.continent, "country": s.country}, ensure_ascii=False))

        # Catalog/instance resolution (no live session needed)
        inst = client.game_server_catalog.resolve_instance("fran2", user_id=12)
        print("fran2 instance:", inst.resolved_node_id, inst.reason)

        # Role endpoint resolution (verified mappings only)
        for role in ["main", "hint", "chat", "watcher"]:
            ep = client.role_endpoint_resolver.resolve(role, user_id=12)
            print(role, "->", ep.node_id, ep.verified, ep.reason)

        # Safe preference change (no fake RPC, no session file writes unless persist=True).
        # For auth flows: set preference before connect/login if you need game-role context;
        # session portability across servers is UNKNOWN and not auto-assumed.
        decision = await client.set_game_server("_best", persist=False, apply=False)
        print("preference:", client.server_preference, "fallback_required:", decision.fallback_required)


if __name__ == "__main__":
    asyncio.run(main())
