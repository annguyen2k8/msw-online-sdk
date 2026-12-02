import asyncio

import pytest

from examples.domains import server_selection_live_diagnostic as diag
from minesweeper_sdk.config import ClientConfig
from minesweeper_sdk.server_selection import GameServerCatalog, ServerProbeResult


def test_diagnostic_groups_all_regions_and_key_servers():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production")
    grouped = diag.group_selectable_by_region(catalog)
    assert list(grouped.keys()) == ["EU", "AS", "NA", "SA", "AU", "AF"]
    all_ids = {n.node_id for nodes in grouped.values() for n in nodes}
    for expected in ["sing2", "hong5", "tok2", "lon2", "syd2", "joh2", "sanp3"]:
        assert expected in all_ids
    # extra instance must not be in selectable grouping
    assert "sing3" not in all_ids
    assert "fran3" not in all_ids


@pytest.mark.asyncio
async def test_diagnostic_probe_uses_bounded_concurrency_and_no_retry(monkeypatch):
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production")
    nodes = catalog.list_selectable()[:6]
    monkeypatch.setattr(catalog, "list_selectable", lambda continent=None: [n for n in nodes if continent is None or n.continent == continent])

    calls = []
    in_flight = 0
    max_in_flight = 0

    async def fake_probe_node(session, node, *, samples=1, timeout=6.0, probe_kind="http_ping", previous_smoothed_ms=None):
        nonlocal in_flight, max_in_flight
        calls.append((node.node_id, samples, timeout, probe_kind))
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.05)
        in_flight -= 1
        ok = node.node_id != nodes[0].node_id
        return ServerProbeResult(
            node_id=node.node_id,
            hostname=node.hostname,
            role=node.role,
            ok=ok,
            probe_kind=probe_kind,
            samples=(12.0,) if ok else (),
            median_latency_ms=12.0 if ok else None,
            mean_latency_ms=12.0 if ok else None,
            smoothed_latency_ms=12.0 if ok else None,
            failure_count=0 if ok else 1,
            success_count=1 if ok else 0,
            error=None if ok else "TimeoutError",
        )

    monkeypatch.setattr(diag, "probe_node", fake_probe_node)
    rows = await diag.probe_selectable_servers(catalog, timeout=6.0, concurrency=2)
    assert len(rows) == 6
    assert len(calls) == 6  # no retries
    assert all(c[1] == 1 for c in calls)
    assert all(c[2] == 6.0 for c in calls)
    assert all(c[3] == "http_ping" for c in calls)
    assert max_in_flight <= 2
    assert any(r.status == "error" and r.error == "TimeoutError" for r in rows)
    assert any(r.status == "ok" and r.latency_ms == 12.0 for r in rows)


def test_diagnostic_best_ranking_is_static_and_no_switch(monkeypatch):
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production")
    ranked = diag.rank_best(catalog, latitude=1.35, longitude=103.82, country="SG")
    assert ranked[0]["server_id"] in {"sing2", "hong5", "tok2", "mum2"}
    assert ranked[0]["continent"] in {"AS"}
    # ensure function does not call any switching/apply APIs (none exist on catalog/policy)
    assert not hasattr(catalog, "apply")
