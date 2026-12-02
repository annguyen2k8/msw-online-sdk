# Quickstart (`minesweeper-sdk`)

## Installation

```bash
pip install --no-build-isolation -e .
```

## Offline Usage (No Network or Credentials Required)

```python
import asyncio
from minesweeper_sdk import MinesweeperClient

async def main():
    async with MinesweeperClient() as client:
        print(client.capabilities)
        print(client.connection_status)

asyncio.run(main())
```

Run the offline protocol CLI inspector:

```bash
python3 -m minesweeper_sdk inspect
python3 -m minesweeper_sdk inspect --role main --status runtime-response-verified
python3 -m minesweeper_sdk inspect --controller GetRanksTableWS
python3 -m minesweeper_sdk inspect --frames
```

## Authorized Live Session Usage

Live `authorize()`, `connect()`, `connect_role()`, `call_rpc()`, `search_players()`, `get_player_profile()`, `get_player_profiles()`, and ecosystem domain services require network access to `https://minesweeper.online/` and an authorized session belonging to the operator:

```python
players = await client.search_players("alex", limit=5)
if players:
    profile = await client.get_player_profile(players[0].id)
    print(profile)

profiles = await client.get_player_profiles([5071, 336987], max_concurrency=2)
online = await client.leaderboards.get_players_online_count()
champs = await client.championship.get_all_championships()
```

## Auth + Game Server Selection

Game server selection is separate from auth endpoint resolution. Main/hint roles are resolved by verified user-id mapping; game role uses explicit/selectable game server preference.

```python
from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig

cfg = ClientConfig(server_selection=ServerSelectionConfig(mode="manual"))
async with MinesweeperClient(cfg) as client:
    # Restore session and optionally set game server preference before connecting game role.
    await client.connect(role="main", session_file="~/.config/minesweeper-sdk/session.json", game_server="lon2")
    await client.connect_role("game")  # resolves selected/resolved game instance; no guessing
```

Safety: no fake server-change RPC, no session-file mutation by server selection, no auto-failover/session portability assumption (`UNKNOWN`).

See [examples/player/player_comparison.py](../examples/player/player_comparison.py), [examples/player/batch_player_lookup.py](../examples/player/batch_player_lookup.py), [examples/domains/ecosystem_overview.py](../examples/domains/ecosystem_overview.py), [examples/domains/marketplace_and_leaderboards.py](../examples/domains/marketplace_and_leaderboards.py), [examples/domains/server_selection.py](../examples/domains/server_selection.py), and [examples/auth/auth_lifecycle.py](../examples/auth/auth_lifecycle.py).
