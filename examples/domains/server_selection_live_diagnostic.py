"""Live read-only diagnostic for server discovery/selection (no switching/login/session writes).

- Loads production GameServerCatalog (static discovery).
- Lists selectable game servers grouped by continent.
- Performs live GET /ping probes (timeout 6s, bounded concurrency, no retry).
- Optionally runs geographic _best ranking when latitude/longitude are provided.

Safety: no set_game_server(apply=True), no reconnect, no login, no OTP, no session file read/write.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict, dataclass
from typing import Any

import aiohttp

from minesweeper_sdk.config import ClientConfig
from minesweeper_sdk.server_selection import (
    BEST_SENTINEL,
    CONTINENT_ORDER,
    GameServerCatalog,
    GameServerNode,
    ServerSelectionPolicy,
    probe_node,
)


@dataclass(slots=True)
class PingRow:
    region: str
    server_id: str
    name: str | None
    country: str | None
    hostname: str
    latency_ms: float | None
    status: str
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_catalog(protocol_root=None) -> GameServerCatalog:
    cfg = ClientConfig()
    return GameServerCatalog(protocol_root=protocol_root or cfg.protocol_root, environment="production")


def group_selectable_by_region(catalog: GameServerCatalog) -> dict[str, list[GameServerNode]]:
    grouped: dict[str, list[GameServerNode]] = {c: [] for c in CONTINENT_ORDER}
    for node in catalog.list_selectable():
        if node.continent in grouped:
            grouped[node.continent].append(node)
    return grouped


async def probe_selectable_servers(
    catalog: GameServerCatalog,
    *,
    timeout: float = 6.0,
    concurrency: int = 6,
    probe_kind: str = "http_ping",
) -> list[PingRow]:
    nodes = catalog.list_selectable()
    sem = asyncio.Semaphore(max(1, concurrency))
    rows_by_id: dict[str, PingRow] = {}

    async with aiohttp.ClientSession() as session:
        async def _one(node: GameServerNode) -> None:
            async with sem:
                result = await probe_node(session, node, samples=1, timeout=timeout, probe_kind=probe_kind)  # type: ignore[arg-type]
            latency = result.smoothed_latency_ms if result.ok else None
            rows_by_id[node.node_id] = PingRow(
                region=node.continent or "UNKNOWN",
                server_id=node.node_id,
                name=node.name,
                country=node.country,
                hostname=node.hostname,
                latency_ms=latency,
                status="ok" if result.ok else "error",
                error=result.error,
            )

        await asyncio.gather(*[_one(n) for n in nodes])

    # stable output: continent order then name/id
    ordered: list[PingRow] = []
    for c in CONTINENT_ORDER:
        for n in catalog.list_selectable(continent=c):
            row = rows_by_id.get(n.node_id)
            if row is not None:
                ordered.append(row)
    return ordered


def rank_best(
    catalog: GameServerCatalog,
    *,
    latitude: float,
    longitude: float,
    country: str | None = None,
) -> list[dict[str, Any]]:
    policy = ServerSelectionPolicy(catalog=catalog, mode="best")
    ranked = policy.rank_best_candidates(user_lat=latitude, user_lon=longitude, user_country=country)
    out = []
    for i, node in enumerate(ranked, start=1):
        out.append({
            "rank": i,
            "server_id": node.node_id,
            "name": node.name,
            "country": node.country,
            "continent": node.continent,
            "hostname": node.hostname,
        })
    return out


def print_table(rows: list[PingRow]) -> None:
    headers = ["region", "server_id", "name", "country", "hostname", "latency_ms", "status", "error"]
    data = [[r.region, r.server_id, r.name or "", r.country or "", r.hostname, "" if r.latency_ms is None else str(int(r.latency_ms)), r.status, r.error or ""] for r in rows]
    widths = [len(h) for h in headers]
    for row in data:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = " | ".join("{:<" + str(w) + "}" for w in widths)
    sep = "-+-".join("-" * w for w in widths)
    print(fmt.format(*headers))
    print(sep)
    for row in data:
        print(fmt.format(*row))


async def main_async(args: argparse.Namespace) -> int:
    catalog = load_catalog()
    grouped = group_selectable_by_region(catalog)

    print("== STATIC CATALOG DISCOVERY (no network, no login, no session file) ==")
    print(f"environment=production selectable={len(catalog.list_selectable())} continents={','.join(CONTINENT_ORDER)}")
    for region in CONTINENT_ORDER:
        nodes = grouped[region]
        print(f"[{region}] count={len(nodes)}")
        for n in nodes:
            print(f"  - {n.node_id}\t{n.name}\t{n.country}\t{n.hostname}")

    print("\n== LIVE PING VERIFICATION (GET /ping, timeout=6s, bounded concurrency, no retry) ==")
    rows = await probe_selectable_servers(
        catalog,
        timeout=args.timeout,
        concurrency=args.concurrency,
        probe_kind="http_ping",
    )
    print_table(rows)

    if args.latitude is not None and args.longitude is not None:
        print("\n== GEOGRAPHIC _BEST RANKING (static haversine; instance resolution UNKNOWN without user_id) ==")
        ranked = rank_best(catalog, latitude=args.latitude, longitude=args.longitude, country=args.country)
        for r in ranked[: args.best_limit]:
            print(json.dumps(r, ensure_ascii=False))
        print("NOTE: _best instance resolution requires authenticated user_id (UNKNOWN here). No server switching performed.")

    print("\nNOTE: This diagnostic did not call set_game_server(apply=True), did not reconnect, did not login/OTP, and did not read/write session files.")
    if args.json:
        payload = {
            "static_catalog": {
                "environment": "production",
                "selectable_count": len(catalog.list_selectable()),
                "regions": {r: [n.node_id for n in grouped[r]] for r in CONTINENT_ORDER},
            },
            "live_ping": [r.to_dict() for r in rows],
            "best_ranking": rank_best(catalog, latitude=args.latitude, longitude=args.longitude, country=args.country)
            if args.latitude is not None and args.longitude is not None else None,
        }
        print("\n== JSON ==")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Read-only live diagnostic for Minesweeper server selection")
    p.add_argument("--latitude", type=float)
    p.add_argument("--longitude", type=float)
    p.add_argument("--country", help="User country code for cnDistanceFactor (e.g. CN/HK)")
    p.add_argument("--timeout", type=float, default=6.0)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--best-limit", type=int, default=10)
    p.add_argument("--json", action="store_true")
    return p


def main() -> int:
    args = build_parser().parse_args()
    if (args.latitude is None) != (args.longitude is None):
        raise SystemExit("--latitude and --longitude must be provided together")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
