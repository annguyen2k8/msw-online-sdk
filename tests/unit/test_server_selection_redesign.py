import pytest

from minesweeper_sdk.config import ClientConfig
from minesweeper_sdk.server_selection import GameServerCatalog, RoleEndpointResolver, ServerSelectionPolicy


@pytest.mark.asyncio
async def test_best_selection_no_geo_returns_fallback_required():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    policy = ServerSelectionPolicy(catalog=catalog, mode="best")
    class S:
        pass
    d = await policy.select_best(S(), user_id=12, user_lat=None, user_lon=None)
    assert d.fallback_required is True
    assert d.selected_node is None


def test_resolver_game_requires_explicit_node():
    cfg = ClientConfig()
    catalog = GameServerCatalog(protocol_root=cfg.protocol_root)
    resolver = RoleEndpointResolver(catalog=catalog)
    ep = resolver.resolve("game")
    assert ep.verified is False
    assert "UNKNOWN" in ep.reason
