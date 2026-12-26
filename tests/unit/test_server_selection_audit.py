import os
from pathlib import Path

import pytest

from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig
from minesweeper_sdk.server_selection import (
    BEST_SENTINEL,
    GameServerCatalog,
    RoleEndpointResolver,
    ServerPreferenceStore,
    ServerSelectionPolicy,
)


def test_catalog_counts_match_frontend_topology():
    cfg = ClientConfig()
    prod = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production")
    dev = GameServerCatalog(protocol_root=cfg.protocol_root, environment="development")
    assert len(prod.list_selectable()) == 28
    assert len(prod.extra_instances) == 12
    assert prod.list_continents() == ["EU", "AS", "NA", "SA", "AU", "AF"]
    assert len(dev.list_selectable()) == 1
    assert dev.get("game1").selectable is True


def test_instance_resolution_order_and_maintenance():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    # tok2 has tok3,tok4 extras
    r = catalog.resolve_instance("tok2", user_id=0)
    assert r.allowed_instances == ("tok2", "tok3", "tok4")
    assert r.resolved_node_id == "tok2"
    r2 = catalog.resolve_instance("tok2", user_id=1)
    assert r2.resolved_node_id == "tok3"
    r3 = catalog.resolve_instance("tok2", user_id=5, maintenance_for={"tok3"})
    assert r3.allowed_instances == ("tok2", "tok4")
    assert r3.resolved_node_id == "tok4"  # 5 % 2 == 1


def test_extra_instance_not_selectable_and_reports_parent():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    r = catalog.resolve_instance("fran3", user_id=12)
    assert r.resolved_node_id is None
    assert r.verified is True
    assert "fran2" in r.reason


@pytest.mark.asyncio
async def test_manual_select_rejects_extra_instance_as_independent_selection():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="manual")

    class S:  # session not used because extra instance should be handled before probe
        pass

    # should resolve to parent selection flow; parent exists so it will try probe - patch probe_node
    from minesweeper_sdk import server_selection as ss
    orig = ss.probe_node
    async def fake_probe(session, node, **kwargs):
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, True, "http_ping", (10.0,), 10.0, 10.0, 10.0, 0, 1)
    ss.probe_node = fake_probe
    try:
        d = await policy.select_manual_or_preferred(S(), user_id=1, requested_server="fran3")
        assert d.selected_node == "fran2"  # parent
        assert d.resolved_instance == "fran3"
    finally:
        ss.probe_node = orig


@pytest.mark.asyncio
async def test_best_select_requires_user_id_no_guess():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="best")
    class S:
        pass
    d = await policy.select_best(S(), user_id=None, user_lat=51.5, user_lon=-0.1)
    assert d.fallback_required is True
    assert d.selected_node is None
    assert any("user_id" in u for u in d.unknowns)


def test_preference_store_atomic_and_corrupt(tmp_path: Path):
    path = tmp_path / "pref.json"
    store = ServerPreferenceStore(path)
    assert store.load() == BEST_SENTINEL
    store.save("lon2")
    assert store.load() == "lon2"
    # corrupt file
    path.write_text("{broken", encoding="utf-8")
    assert store.load() == BEST_SENTINEL
    # missing dir
    p2 = tmp_path / "nested/dir/pref.json"
    store2 = ServerPreferenceStore(p2)
    store2.save("_best")
    assert p2.exists()
    if os.name != "nt":
        assert (p2.stat().st_mode & 0o777) == 0o600


@pytest.mark.asyncio
async def test_set_game_server_apply_failure_reports_unknown_portability(monkeypatch):
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
    async with MinesweeperClient(cfg) as client:
        client.auth.state._session_token = "s"
        client.auth.state._ticket = "t"
        client.auth.state.ticket_expires_at_ms = 9999999999999
        client.auth.state.user_id = 12
        client.auth.state.revoked = False
        events = []
        client.on_event("server_selection_apply_failed", lambda n,p: events.append(p))
        async def boom(*args, **kwargs):
            raise RuntimeError("boom")
        monkeypatch.setattr(client, "connect_role", boom)
        from minesweeper_sdk import server_selection as ss
        orig = ss.probe_node
        async def fake_probe(session, node, **kwargs):
            return ss.ServerProbeResult(node.node_id, node.hostname, node.role, True, "http_ping", (10.0,), 10.0, 10.0, 10.0, 0, 1)
        ss.probe_node = fake_probe
        try:
            with pytest.raises(RuntimeError):
                await client.set_game_server("lon2", apply=True)
        finally:
            ss.probe_node = orig
        assert events
        assert events[0]["session_portability"] == "UNKNOWN"
        assert client._server_preference_needs_apply is True


def test_role_endpoint_resolver_mappings():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    r = RoleEndpointResolver(catalog=catalog, environment="production")
    assert r.resolve("main", user_id=0).node_id == "main1"
    assert r.resolve("main", user_id=9).node_id == "main10"
    assert r.resolve("hint", user_id=3).node_id == "hint4"
    assert r.resolve("chat").node_id == "chat1"
    assert r.resolve("watcher").node_id == "watcher1"
    g = r.resolve("game", selected_game_node="lon2")
    assert g.verified and g.node_id == "lon2"
    assert r.resolve("factory").verified is False
