import pytest

from minesweeper_sdk.config import ClientConfig, ServerSelectionConfig
from minesweeper_sdk.roles.server_selection import RoleFailoverManager
from minesweeper_sdk.rpc.correlation import PendingRequestTracker, RequestIdAllocator
from minesweeper_sdk.server_selection import ServerProbeResult, ServerSelector, load_topology_nodes


def test_load_topology_nodes_from_protocol_root():
    cfg = ClientConfig()
    nodes = load_topology_nodes(cfg.protocol_root)
    assert any(n.role == "main" for n in nodes)
    assert any(n.role == "game" for n in nodes)
    assert any(n.node_id == "production" for n in nodes)


def test_server_selector_picks_lowest_median():
    cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="auto"))
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto")
    probes = [
        ServerProbeResult("main2", "main2.minesweeper.online", "main", True, (120.0, 130.0), 125.0, 125.0, 0, 2),
        ServerProbeResult("main3", "main3.minesweeper.online", "main", True, (40.0, 50.0), 45.0, 45.0, 0, 2),
    ]
    decision = sel.select_from_probes("main", probes)
    assert decision.selected_node == "main3"


def test_server_selector_hysteresis_keeps_current():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto", switch_margin_ms=100.0)
    probes = [
        ServerProbeResult("main2", "main2.minesweeper.online", "main", True, (90.0,), 90.0, 90.0, 0, 1),
        ServerProbeResult("main3", "main3.minesweeper.online", "main", True, (50.0,), 50.0, 50.0, 0, 1),
    ]
    decision = sel.select_from_probes("main", probes, current_node="main2")
    assert decision.selected_node == "main2"
    assert "hysteresis" in decision.reason


def test_server_selector_preferred_falls_back():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="preferred", preferred_server="main9")
    probes = [
        ServerProbeResult("main9", "main9.minesweeper.online", "main", False, (), None, None, 2, 0, "TimeoutError"),
        ServerProbeResult("main3", "main3.minesweeper.online", "main", True, (50.0,), 50.0, 50.0, 0, 1),
    ]
    decision = sel.select_from_probes("main", probes)
    assert decision.selected_node == "main3"
    assert "preferred main9 unavailable" in decision.reason


@pytest.mark.asyncio
async def test_failover_refuses_when_pending_rpcs():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto", failure_threshold=1)
    tracker = PendingRequestTracker()
    alloc = RequestIdAllocator(1000, 1001)
    tracker.allocate_and_register(alloc, "chat1", "GetContactsWS")
    manager = RoleFailoverManager(config=cfg, selector=sel, tracker=tracker)
    sel.mark_failure("chat1")

    async def connect_fn(role, node=None):
        raise AssertionError("should not connect during pending RPC")

    result = await manager.maybe_failover(role="chat", current_node="chat1", http_session=object(), connect_fn=connect_fn)
    assert result.switched is False
    assert "pending RPCs" in result.reason
    tracker.cancel("chat1", 1000)


@pytest.mark.asyncio
async def test_failover_connects_when_no_pending_and_threshold_reached():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto", failure_threshold=1)
    tracker = PendingRequestTracker()
    manager = RoleFailoverManager(config=cfg, selector=sel, tracker=tracker)
    sel.mark_failure("chat1")

    async def fake_select(*args, **kwargs):
        return type("D", (), {"selected_node": "chat1", "reason": "ok"})()

    # force a different target by returning a fake node id; chat only has chat1 in topology, so mock decision
    class D:
        selected_node = "chat2"
        reason = "ok"

    async def fake_select_node(http_session, role, current_node=None):
        return D()

    manager.select_node = fake_select_node  # type: ignore[method-assign]
    calls = []

    async def connect_fn(role, node=None):
        calls.append((role, node))

    result = await manager.maybe_failover(role="chat", current_node="chat1", http_session=object(), connect_fn=connect_fn)
    assert result.switched is True
    assert result.to_node == "chat2"
    assert calls == [("chat", "chat2")]


@pytest.mark.asyncio
async def test_failover_refuses_identity_bound_role():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto", failure_threshold=1)
    tracker = PendingRequestTracker()
    manager = RoleFailoverManager(config=cfg, selector=sel, tracker=tracker)
    sel.mark_failure("main1")

    async def connect_fn(role, node=None):
        raise AssertionError("should not failover identity-bound role")

    result = await manager.maybe_failover(role="main", current_node="main1", http_session=object(), connect_fn=connect_fn)
    assert result.switched is False
    assert "identity-bound" in result.reason


@pytest.mark.asyncio
async def test_failover_refuses_manual_mode():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="manual", failure_threshold=1)
    tracker = PendingRequestTracker()
    manager = RoleFailoverManager(config=cfg, selector=sel, tracker=tracker)
    sel.mark_failure("chat1")

    async def connect_fn(role, node=None):
        raise AssertionError("should not failover in manual mode")

    result = await manager.maybe_failover(role="chat", current_node="chat1", http_session=object(), connect_fn=connect_fn)
    assert result.switched is False
    assert "manual" in result.reason.lower()


@pytest.mark.asyncio
async def test_failover_respects_limit():
    cfg = ClientConfig()
    sel = ServerSelector(protocol_root=cfg.protocol_root, mode="auto", failure_threshold=1, max_failovers=1)
    tracker = PendingRequestTracker()
    manager = RoleFailoverManager(config=cfg, selector=sel, tracker=tracker)
    sel.note_switch("chat")  # consume failover budget

    class D:
        selected_node = "chat2"
        reason = "ok"

    async def fake_select_node(http_session, role, current_node=None):
        return D()

    manager.select_node = fake_select_node  # type: ignore[method-assign]
    sel.mark_failure("chat1")

    async def connect_fn(role, node=None):
        raise AssertionError("should not exceed failover limit")

    result = await manager.maybe_failover(role="chat", current_node="chat1", http_session=object(), connect_fn=connect_fn)
    assert result.switched is False
    assert "limit reached" in result.reason
