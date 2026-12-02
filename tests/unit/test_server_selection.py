import asyncio
from pathlib import Path

import pytest

from minesweeper_sdk.config import ClientConfig, ServerSelectionConfig
from minesweeper_sdk.server_selection import (
    BEST_SENTINEL,
    GameServerCatalog,
    RoleEndpointResolver,
    ServerPreferenceStore,
    ServerSelectionPolicy,
    ServerSelector,
    load_topology_nodes,
)


def test_game_catalog_loads_selectable_nodes_only_for_ui():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root, environment="production")
    selectable = catalog.list_selectable()
    assert len(selectable) == 28
    assert all(n.role == "game" and n.continent is not None for n in selectable)
    assert all(n.selectable for n in selectable)
    # extra instances exist but not selectable
    fran3 = catalog.get("fran3")
    assert fran3 is not None
    assert fran3.continent is None
    assert fran3.is_extra_instance is True
    assert fran3 not in selectable


def test_instance_resolution_user_modulo():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    # fran2 has extraInstances ["fran3"] in production
    r0 = catalog.resolve_instance("fran2", user_id=0)
    r1 = catalog.resolve_instance("fran2", user_id=1)
    assert r0.allowed_instances == ("fran2", "fran3")
    assert r0.resolved_node_id == "fran2"
    assert r1.resolved_node_id == "fran3"
    assert r0.verified is True


def test_instance_resolution_maintenance_exclusion():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    r = catalog.resolve_instance("fran2", user_id=1, maintenance_for={"fran3"})
    assert r.allowed_instances == ("fran2",)
    assert r.resolved_node_id == "fran2"
    assert "fran3" in r.maintenance_excluded


def test_instance_resolution_unknown_user_id_is_explicit():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    r = catalog.resolve_instance("fran2", user_id=None)
    assert r.resolved_node_id is None
    assert r.allowed_instances == ("fran2", "fran3")
    assert r.verified is False
    assert "UNKNOWN" in r.reason


def test_role_endpoint_resolver_verified_mappings():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    resolver = RoleEndpointResolver(catalog=catalog, environment="production")
    assert resolver.resolve("main", user_id=12).node_id == "main3"
    assert resolver.resolve("hint", user_id=12).node_id == "hint1"
    assert resolver.resolve("chat").node_id == "chat1"
    assert resolver.resolve("watcher").node_id == "watcher1"
    game = resolver.resolve("game", selected_game_node="lon2")
    assert game.node_id == "lon2"
    assert game.verified is True


def test_role_endpoint_resolver_unknown_is_safe():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    resolver = RoleEndpointResolver(catalog=catalog, environment="production")
    r = resolver.resolve("factory")
    assert r.verified is False
    assert "UNKNOWN" in r.reason
    r2 = resolver.resolve("main", user_id=None)
    assert r2.verified is False


def test_best_ranking_uses_geo_and_distance_factors():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="best")
    # Near London
    ranked = policy.rank_best_candidates(user_lat=51.5, user_lon=-0.1, user_country="GB")
    assert ranked
    assert ranked[0].node_id == "lon2"
    # CN user should favor hong5 by cnDistanceFactor (1 vs 2) at equal/close distance? Use coords near Hong Kong
    ranked_cn = policy.rank_best_candidates(user_lat=22.3, user_lon=114.2, user_country="CN")
    assert ranked_cn[0].node_id == "hong5"


class _FakeResponse:
    def __init__(self, status=200, body="OK"):
        self.status = status
        self._body = body

    async def text(self):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeSession:
    def __init__(self, results):
        self.results = results  # node_id -> list of (ok, latency_ms_or_exc)

    def get(self, url, timeout=None):
        # extract node from https://{node}.minesweeper.online/ping
        host = url.split("//", 1)[1].split("/")[0]
        node = host.split(".")[0]
        plan = self.results.get(node, [(True, 10.0)])
        ok, val = plan.pop(0)
        if not ok:
            raise TimeoutError(val)
        return _FakeResponse(200, "OK")


@pytest.mark.asyncio
async def test_policy_manual_probe_success_and_failure():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="manual", probe_timeout=6.0)
    session = _FakeSession({"lon2": [(True, 20.0)]})
    # monkeypatch probe_node to use deterministic timing
    from minesweeper_sdk import server_selection as ss

    async def fake_probe(session, node, *, samples=1, timeout=6.0, probe_kind="http_ping", previous_smoothed_ms=None):
        return ss.ServerProbeResult(node.node_id, node.hostname, node.role, True, probe_kind, (20.0,), 20.0, 20.0, 20.0, 0, 1)

    orig = ss.probe_node
    ss.probe_node = fake_probe
    try:
        d = await policy.select_manual_or_preferred(session, user_id=12, requested_server="lon2")
        assert d.selected_node == "lon2"
        assert d.resolved_instance == "lon2"
        assert d.fallback_required is False
    finally:
        ss.probe_node = orig


@pytest.mark.asyncio
async def test_policy_manual_unknown_node_fallback_required():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="manual")
    session = _FakeSession({})
    d = await policy.select_manual_or_preferred(session, user_id=12, requested_server="nope")
    assert d.selected_node is None
    assert d.fallback_required is True


def test_preference_store_roundtrip(tmp_path: Path):
    p = tmp_path / "pref.json"
    store = ServerPreferenceStore(p)
    assert store.load() == BEST_SENTINEL
    store.save("lon2")
    assert store.load() == "lon2"


def test_compat_server_selector_wrapper():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto")
    nodes = sel.nodes
    assert any(n.node_id == "lon2" for n in nodes)
    games = sel.candidates_for_role("game")
    assert all(n.role == "game" for n in games)
    # select_from_probes compat
    from minesweeper_sdk.server_selection import ServerProbeResult
    probes = [
        ServerProbeResult("lon2", "lon2.minesweeper.online", "game", True, "http_ping", (30.0,), 30.0, 30.0, 30.0, 0, 1),
        ServerProbeResult("ams2", "ams2.minesweeper.online", "game", True, "http_ping", (10.0,), 10.0, 10.0, 10.0, 0, 1),
    ]
    d = sel.select_from_probes("game", probes)
    assert d.selected_node == "ams2"


def test_load_topology_nodes_compat():
    cfg = ClientConfig()
    nodes = load_topology_nodes(cfg.protocol_root)
    assert any(n.role == "main" for n in nodes)
    assert any(n.role == "game" for n in nodes)
