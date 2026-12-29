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

Run the official CLI:

```bash
msw-sdk --help
msw-sdk --version

# Offline SDK capabilities and protocol inspection (no network or credentials)
msw-sdk info --json
msw-sdk inspect --json

# Local session metadata only (no network, no secret/token values)
msw-sdk session inspect --session-file ~/.config/minesweeper-sdk/session.json --json

# Explicit login; save session only when requested
msw-sdk auth login --username you@example.com --save-session --session-file ~/.config/minesweeper-sdk/session.json --json

# Explicit network verification / restore
msw-sdk auth status --session-file ~/.config/minesweeper-sdk/session.json --live --json
msw-sdk session restore --session-file ~/.config/minesweeper-sdk/session.json --json

# Read-only profile commands (network)
msw-sdk profile --user-id 123456 --json
msw-sdk profile inventory --user-id 123456 --json
msw-sdk profile equipment --session-file ~/.config/minesweeper-sdk/session.json --json
msw-sdk profile talents --session-file ~/.config/minesweeper-sdk/session.json --json

# Explicit logout; optionally delete local session file
msw-sdk auth logout --session-file ~/.config/minesweeper-sdk/session.json --delete-session-file --json
```

Deprecated legacy entrypoint (`minesweeper-sdk` / `python3 -m minesweeper_sdk`) remains temporarily for backward compatibility and emits a deprecation warning; use `msw-sdk info --json` and `msw-sdk inspect --json` instead:

```bash
python3 -m minesweeper_sdk inspect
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

## Profile, Inventory, and Equipment Metadata (M12)

```python
profile = await client.get_player_profile(5071)
if profile:
    print(profile.id, profile.username)
    print(profile.popup_rand_id)      # verified/observed top-level field when present
    print(profile.raw_payload)         # full preserved payload for unverified fields

user = await client.account.get_user_info(5071)
if user:
    print(user["id"], user.get("username"))  # dict-like backward compatibility
    print(user.raw_payload)

inv = await client.equipment.get_user_items(5071)
if inv:
    print(inv.items)                   # observed IDs/counts/structures; names not fabricated
    print(inv.extra, inv.raw_payload)

eq = await client.equipment.get_equipment_data()
if eq:
    print(eq.available_eq_items)       # runtime-response-verified top-level field
    print(eq["slots"])                # dict-like backward compatibility
```

Limitations: item/equipment display names and internal slot/item schemas are exposed only when backed by verifiable evidence; otherwise raw IDs/structures are preserved and documented as unverified.

## Profile Metadata Catalog (M13)

```python
from minesweeper_sdk import load_profile_metadata_catalog

catalog = load_profile_metadata_catalog()  # bundled en-1064 static catalog
gem = catalog.lookup_gem(1)
print(gem.display_name if gem else None)  # "Topaz" (observed/static)

# Unknown IDs are unresolved, never fabricated
print(catalog.lookup_gem(999999))  # None
```

Limits: build/locale-specific (`1064`/`en`) static labels only; does not decode inventory equipment `itemType` IDs or prove instance-name mappings.

## Inventory/Equipment metadata resolver (M18)

```python
from minesweeper_sdk import resolve_inventory_metadata, resolve_inventory_metadata_many

print(resolve_inventory_metadata("1").to_dict())      # gem -> Topaz (resolved/static-observed)
print(resolve_inventory_metadata("51").to_dict())     # token -> Minetoken (generic static label)
print(resolve_inventory_metadata("999999", category="gem").to_dict())  # ambiguous/unresolved (no fabrication)

batch = resolve_inventory_metadata_many(["1", "17", "42", "4000000123"])
for r in batch:
    print(r.input_id, r.category, r.resolution_status, r.display_name)
```

Limits: build-1064/en static-observed evidence only. Unknown/ambiguous/unsupported IDs are explicit. No runtime-verified inventory names without real fixtures.

## Inventory/Equipment itemType decode (M14, observed/static)

```python
from minesweeper_sdk import decode_equipment_item_type, resolve_equipment_item_type

decoded = decode_equipment_item_type("352202662")  # observed formula vector
print(decoded.type_id, decoded.gem_id, decoded.rarity_id, decoded.quality)

resolved = resolve_equipment_item_type("352202662")  # attaches M13 labels when safe
print(resolved.type_name, resolved.gem_name, resolved.rarity_type_name)
print(resolved.unresolved_reason)  # None or reason; never fabricated
```

Limits: build-1064 static-code-observed decoder only; not runtime-verified against live API fixtures. Preserve raw IDs/payloads.

## Runtime profile evidence pipeline (M16, local-only)

```python
from minesweeper_sdk.evidence_pipeline import load_fixture_file, save_redacted_fixture

# User-supplied redacted fixture only (no login/network/capture performed by SDK).
imported, report = load_fixture_file("my_profile_fixture.redacted.json")
save_redacted_fixture(imported, "evidence/local/my_profile_fixture.redacted.json")
print(report.status.value)  # runtime_candidate/incomplete/template/...; never auto runtime_verified
```

Limits: local import/redaction/validation/report only. No login/2FA, no session reads, no RPC, no network capture, no auto runtime verification.

## Runtime schema verification (M17, local-only)

```python
from minesweeper_sdk.evidence_pipeline import (
    build_schema_contract_from_fixture,
    compare_schema_contracts,
    load_fixture_file,
)

old, _ = load_fixture_file("evidence/local/GetUserItemsWS.build1064.redacted.json")
new, _ = load_fixture_file("evidence/local/GetUserItemsWS.build1065.redacted.json")
drift = compare_schema_contracts(
    build_schema_contract_from_fixture(old),
    build_schema_contract_from_fixture(new),
)
print(drift.has_changes, len(drift.items))
```

Limits: compares only user-supplied/local evidence. No auto-capture, no runtime-verified claim without real runtime fixtures.


## M20 profile data integration (pure-data, provenance-preserving)

```python
from minesweeper_sdk import integrate_profile_data

# snapshots are objects you already fetched via existing SDK APIs (no network in this step)
integrated = integrate_profile_data(
    detail=detail,                 # PlayerProfile / None
    info=info,                     # UserProfileSummary / None
    items=items,                   # UserItemsInventory / None
    equipment=equipment,           # EquipmentSnapshot / None
    talents=talents,               # TalentsSnapshot / None
    mercy=mercy,                   # MercySystemSnapshot / None
    talent_points=talent_points,   # TalentPointsTableSnapshot / None
    resolve_metadata=True,         # optional local static catalog resolution
    source_build="1064",           # optional provenance label only when known
    source_locale="en",            # optional provenance label only when known
)

print(integrated.fields["username"].state)   # present/conflict/missing/...
print(integrated.fields["username"].candidates)
print(integrated.conflicts)                  # explicit, no canonical guess
print(integrated.unresolved)                 # unresolved IDs/metadata
```

Limits: integration does not call endpoints, does not mutate source snapshots, does not invent missing values/names, and does not auto-verify runtime semantics. Static metadata labels remain static-observed provenance only.
