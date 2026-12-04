# Handoff: M14 Inventory & Equipment Schema Discovery

## Scope
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M14: `d7858b3` (`feat(m13): add provenance-backed profile metadata catalog`)
- Milestone: M14 inventory/equipment schema discovery + evidence-bounded implementation
- Constraints respected: no live account/session use, no RPC calls, no side effects, no credential/session file access, no remote configured/pushed. Preserved unrelated dirty `examples/auth/authenticated_quickstart.py` (not staged/committed). Discovery used local repo assets/evidence only.

## Phase 1 — Evidence Discovery (checked)

| Source | What was checked | Result | Evidence level |
|---|---|---|---|
| `protocol/controllers/GetUserItemsWS.json` | Request/response schema evidence | Request has `userId` (static-derived). Response static-derived, no field list. | **Static-derived** |
| `protocol/controllers/GetEquipmentDataWS.json` | Request/response schema evidence | Request null. Response runtime-response-verified top-level field names only: `userStat,availableEqItems,slots,refreshment,actualBoosts,bonuses,eliteAdded`. Internal structures not verified. | **Verified (top-level names only)** |
| `protocol/controllers/GetCustomTalentsDataWS.json` / `GetCustomTalentDetailDataWS.json` / `GetEqQualityWS.json` | Related endpoint schemas | Static-derived request/response only; no internal field schema. | **Static-derived** |
| `discovery/ws_controller_callsites.json` | Runtime/static callsite payload shapes | `GetUserItemsWS` shapes: `{userId,userCoins,items,eq,tokensUsed,ct,customTalentData}` and `{userCoins,items}`. `GetEquipmentDataWS`: `{userStat,availableEqItems,slots,refreshment,actualBoosts,bonuses,eliteAdded}`. `GetCustomTalentsDataWS`: `{userItems,userCt,customTalentData,maxSlots,sales}` and `{userCt,customTalentData,sales,user,estPrice}`. `GetCustomTalentDetailDataWS`: `{talent,logs,userData,trade,estPrice,inUse}`. `GetEqQualityWS`: `{eqQuality}`. | **Observed (static callsite shapes)** |
| `assets/index-1064.js` (build 1064, local) | Equipment/inventory client decoding/rendering logic | Found `i152` (itemType decoder), `i153/i154` (encoder/code), `g286` (rarity), `P20`/`P19/G20/C26` constants, `g224` (availableEqItems filtering), `g68/g288` (eq quality/perfect level), item category ID lists (`G23,P23,P24,A29,T28,T29...`), `i178` equipment range `>=550 && <4e9`. Shop/slot UI uses `slot.id,isLocked,isSold,gemType,price,itemType,perfectItemType`. | **Observed (static code, build 1064)** |
| `assets/en-1064.js` (build 1064, local) | Labels for categories/rarity/types | Confirms type/rarity/part/gem/coin names used by M13 catalog. | **Observed** |
| `evidence/LIVE_VERIFIED/raw_capture_redacted.json` | Runtime payload fixtures | No `GetUserItemsWS`/`GetEquipmentDataWS`/custom talent/eqQuality payloads present. | **No evidence** |
| `docs/API_REFERENCE.md`, M12/M13 handoffs, existing tests | Existing SDK contract | M12 preserves raw/extra; M13 provides static labels only. | **Verified (repo state)** |

No new live data collected. No GET to external sources needed; local bundled assets already present.

## Phase 2 — Schema Findings

### `GetUserItemsWS` (observed callsite shapes; not runtime-verified)

| Field/path | Observed type | Cardinality | Representative/known values | Proposed semantics | Evidence | Evidence level | Confidence | M13 mapping |
|---|---|---|---|---|---|---|---|---|
| `userId` | int | optional in second shape | callsite passes `u.u25.id` / `this.u27` | target user id | callsite + existing SDK usage | observed | medium | none |
| `userCoins` | number | present in observed shapes | coins | user coin balance | callsite + r170 usage | observed | medium | none |
| `items` | object/map (id->count) | 1 | iterated by key in r170/g224/g290; keys compared to category lists | inventory counts keyed by item ID string | index-1064.js r170/g224/g290 | observed | medium | gem/part/coin/token category IDs map by ID list; equipment keys may be encoded itemType (unverified runtime) |
| `eq` | object/map (slot index -> itemType) | 1 | indexed by 0-4 in g68/g288/g224/i34; values passed to i152 | equipped itemType by slot position (0-4) | index-1064.js g68/g288/g224/i34 | observed | medium | decoded equipment itemType can map to type/rarity/gem labels (static formula) |
| `tokensUsed` | object/map | optional | keyed by token-like numbers (`+l-50`) in r170 | token usage counters by token id | index-1064.js r170 | observed | low | token category list T28 observed |
| `ct` | object/map or array-like | optional | passed to `g260(s,n,o)` in r170 | custom talent inventory/ownership container | index-1064.js r170 | observed | low | unresolved |
| `customTalentData` | object/map | optional | passed to `g260(s,n,o)` and be.r112 | custom talent metadata keyed by talent id (observed) | index-1064.js r170 | observed | low | talent name labels exist in M13 by `talent_<id>` (static label only) |

### `GetEquipmentDataWS` (top-level verified; internals observed only)

| Field/path | Observed type | Cardinality | Known values / examples | Proposed semantics | Evidence | Evidence level | Confidence | M13 mapping |
|---|---|---|---|---|---|---|---|---|
| `userStat` | object/null | 1 | has `coins,items,exp,score,eq` in r20 | player stat/economy/equipment container | protocol schema verified names + r20 usage | top-level verified, internal observed | medium | none |
| `userStat.coins` | number | optional | `this.u40=t?t.coins:0` | coins | r20 | observed | medium | none |
| `userStat.items` | object/map | optional | `this.u29=t?.items??{}` | inventory item counts by ID | r20 | observed | medium | category by ID lists |
| `userStat.exp` / `userStat.score` | number | optional | displayed/compared | progression stats | r20 | observed | medium | none |
| `userStat.eq` | object/map | optional | indexed 0-4, values itemType | equipped itemType per slot index | r20/g68/g288 | observed | medium | equipment decoder + M13 type/rarity labels |
| `availableEqItems` | object/map (itemType->count) | 1 | iterated in g224 | available unequipped equipment itemType counts | r20/g224 | observed | medium | equipment decoder + M13 type/rarity labels |
| `slots` | array | 1 | each element has `itemType,price,gemType,id,isLocked,isSold,perfectItemType` in r20/r76 | shop/refresh slot offers/state | r20/r76 | observed | medium | gemType resolves via M13 gem IDs when 1-10 |
| `refreshment` | object | 1 | `refreshesAt,refreshPrice,refreshments` | workshop refresh state | r20/r78/u42 | observed | medium | none |
| `actualBoosts` | object/map | 1 | keyed by `s.itemType`, timestamp-like values | active boost expiry by itemType | r20/r76/g290 | observed | medium | key may be encoded equipment itemType (unverified runtime) |
| `bonuses` | object | 1 | passed to We.r227 | computed bonus totals | r20 | observed | low | none |
| `eliteAdded` | bool | 1 | toggles elite menu | elite entitlement flag | r20 | observed | medium | none |

### Equipment itemType encoding (static-code-derived, build 1064)

| Field/path | Type | Proposed semantics | Evidence | Evidence level | Confidence |
|---|---|---|---|---|---|
| `itemType` (encoded) | numeric string/int | Encoded equipment identity containing type/props/gem/upgrade or custom-perfect gem bits | index-1064.js `i152/g286/i153/i154/P20` | observed (static code) | medium |
| `type` | int 0-4 | equipment type (`Engine,Hull,Torpedoes,Radar,Sonar`) | i152 + en-1064 `equipment_item_0..4` | observed | high for label mapping; medium for runtime domain |
| `gem` | int 1-10 (legacy branch) | gem/material selector used by render (`gem_1..10`) | i152 + G20/G23 usage | observed | medium |
| `upgrade` | int | upgrade level component | i152/i154 | observed | low-medium |
| `quality` | int | computed quality score | i152/g286 | observed | medium |
| `rarity` | int 0-6 | derived rarity tier | g286 + rarity labels | observed | medium |
| `perfectLevel` | int | perfect/custom level indicator | i152/g68/g288 | observed | medium |
| `props[0..4]` | int | per-stat/prop components (names unknown) | i152/i154 | observed structure only | low |
| `gems[]` | int[] | custom/perfect gem bit components (1-15) | i152 P20 branch | observed | low-medium |

**Important ambiguity:** no live API fixture proves that `GetUserItemsWS.items` keys / `GetEquipmentDataWS.availableEqItems` keys / `eq` values are exactly this encoded itemType in every context. Decoder is therefore safe as "observed static decoder", not a verified API contract.

### Custom talent / quality endpoints (limited)

| Endpoint/field | Proposed semantics | Evidence | Level | Confidence |
|---|---|---|---|---|
| `GetCustomTalentsDataWS.userItems` | inventory-like map used by custom talents UI | callsite + r158 | observed | low |
| `GetCustomTalentsDataWS.userCt` | user's custom talent id list/ownership | r158/r20 | observed | low |
| `GetCustomTalentsDataWS.customTalentData` | map keyed by talent id with quality/reqs/rarity etc (fields unknown) | r158/r20/r159 usage | observed | low |
| `GetCustomTalentsDataWS.maxSlots/sales/user/estPrice` | slot limit / market sales / target user / estimated price | callsites | observed | low |
| `GetCustomTalentDetailDataWS.talent/logs/userData/trade/estPrice/inUse` | detail payload sections | callsite | observed | low |
| `GetEqQualityWS.eqQuality` | quality metadata map | callsite/schema | static-derived/observed | low |

## Phase 3 — M13 Cross-reference (provenance-safe)

Mappings proven safe to expose as **label lookups** (not runtime identity proof):

| Runtime/static identifier | M13 catalog entity | Mapping basis | Status |
|---|---|---|---|
| gem/material id `1..10` (`G23`, decoder `gem`) | `gem` (`gem_1..gem_10`) | index-1064.js uses `i("gem_"+id)` and G23 list matches catalog IDs/names | **Observed/proven-safe label mapping** |
| part id `17..19,20..29` (`P23`) | `equipment_part` | static ID list + `equipment_parts_<id>` keys in en-1064.js | **Observed** |
| arena coin id `40..50` (`A29`) | `arena_coin` | static ID list + locale keys | **Observed** |
| equipment type `0..4` | `equipment_type` | decoder `type=t%5`, render `equipment_item_<type>` | **Observed** |
| rarity `0..6` | `equipment_rarity` | g286 output range + locale keys | **Observed** |
| rarity+type (`rarity`,`type`) | `equipment_item_name` | r237 uses `equipment_item_<rarity>_<type>` | **Observed** |
| talent numeric IDs (cataloged) | `talent_name` | static locale keys `talent_<id>` | **Observed label only** (not full runtime schema) |

Not proven / not mapped:
- Encoded equipment `itemType` -> canonical inventory instance name/DB id.
- Any `GetUserItemsWS` item key -> human name except when key is a known category ID (gem/part/coin/token) and caller chooses to interpret it as such.
- Custom talent instance IDs (`>=4e9` range observed) -> display names/semantics.
- `eqQuality` values -> names.

## Phase 4 — Implementation (evidence-bounded)

Added a read-only, no-network decoder/resolver module; no auth/transport changes.

### New
- `src/minesweeper_sdk/equipment_codec.py`
  - `decode_equipment_item_type()` — build-1064 observed `i152/g286`-style structural decode.
  - `resolve_equipment_item_type()` — attaches M13 labels (type/rarity/gem/rarity+type) only when safe.
  - `is_probably_encoded_equipment_item_type()` — heuristic guard (uses `i178` range and known small ID categories).
  - `classify_inventory_item_id()` — observed category classification for known ID lists/ranges.
  - dataclasses: `EquipmentItemTypeDecoded`, `EquipmentItemResolution`.

### Changed
- `src/minesweeper_sdk/__init__.py` — exports decoder/resolver APIs.
- `docs/API_REFERENCE.md` — M14 section + limits.
- `docs/QUICKSTART.md` — M14 usage snippet + limits.
- `tests/unit/test_m14_inventory_equipment_schema.py` — static-formula vectors, unknown/non-equipment safety, category classification, provenance.

### Intentionally not implemented
- No automatic mutation/normalization of `UserItemsInventory`/`EquipmentSnapshot` raw payloads.
- No network metadata fetch.
- No guessed display names for encoded itemType instances.
- No forced "verified" labels for runtime semantics.

## Phase 5 — Tests & Validation

Commands run:

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest tests/unit/test_m14_inventory_equipment_schema.py -q` | **6 passed** |
| `PYTHONPATH=src python -m pytest tests/unit/test_m13_profile_metadata.py tests/unit/test_m12_profile_api.py -q` | **13 passed** |
| `PYTHONPATH=src python -m pytest -q` | **216 passed, 1 skipped** |
| `PYTHONPATH=src python -m ruff --version` | unavailable (`No module named ruff`) |
| `mypy` | not rerun; known Termux blocker (`ast_serialize.abi3.so` / `PyExc_TypeError` dlopen failure, mypy 2.4.1) |

Skipped (pre-existing opt-in): `tests/integration/test_auth_live_optin.py:17`.

## Git / Handoff

- `git status` before M14: dirty only `examples/auth/authenticated_quickstart.py` (preserved).
- M14 commit contains only M14 files.
- No remote configured/changed; no push.

## Unresolved Issues / Next Steps
- Capture redacted real fixtures for `GetUserItemsWS` and `GetEquipmentDataWS` (authorized test session) to verify that `items` keys / `eq` values / `availableEqItems` keys are encoded itemType values as decoder assumes.
- Confirm `slots[]` schema and `actualBoosts` key semantics with fixture-backed tests.
- Verify `tokensUsed` key mapping (`+l-50` observed) and `ct/customTalentData` structure.
- Resolve `GetEqQualityWS.eqQuality` value semantics.
- Add build/locale-aware resolver selection when new assets/fixtures are captured.
- Run mypy/ruff in a compatible environment.
