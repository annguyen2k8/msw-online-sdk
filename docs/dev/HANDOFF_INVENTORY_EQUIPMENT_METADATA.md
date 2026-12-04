# Handoff: Inventory & Equipment Metadata Resolution (M18)

## Scope / constraints
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M18: `44132ef` (`feat(m17): add runtime schema verification pipeline`)
- Read before changes: `docs/dev/HANDOFF_RUNTIME_SCHEMA_VERIFICATION.md`, M13/M14/M15/M16/M17 modules.
- No login/OTP, no authenticated RPC, no session/credential reads, no network capture, no automatic account-data collection.
- No fake item/equipment names. No static metadata promoted to runtime-verified.
- Unrelated dirty file preserved (not staged/committed): `examples/auth/authenticated_quickstart.py`.

## Phase 1 — Metadata source audit

| Source | Path | Build/locale | Category/semantics | Provenance | Verification | Limits/ambiguity |
|---|---|---|---:|---|---|---|
| M13 static locale catalog | `src/minesweeper_sdk/data/profile_metadata_catalog.en-1064.json` (from `assets/en-1064.js`, cross-ref `assets/index-1064.js`) | 1064 / en | gem names, equipment type/rank/rarity labels, equipment parts, arena coins (full/short), talent names, EMC token label | local repo static assets; sha256 recorded in catalog provenance | **static_observed** | build/locale-specific; not runtime API payload verified; no encoded inventory instance names |
| Bundle ID lists | `assets/index-1064.js` (`G23/P23/A29/T28/A30-36/E25/E26/...`) | 1064 | category ID membership (gems/parts/arena coins/tokens/arena tickets/candies/etc.) | local repo static JS | **static_observed** | list membership only; not a runtime schema; some IDs have only generic UI labels |
| Item render mapping | `assets/index-1064.js` `r112` | 1064 | maps known IDs to UI labels: gems (`gem_*`), arena coins (`arena_coins_short_*`), token (`emc_token` generic), equipment parts (`equipment_parts_*`), arena tickets (`arena_type_*`+level), candy (`candy_*`), fixed resources (`activity_points`, `honor_points`, `vip_coins`, USDT), essence (`essence_*`), decoded equipment (`i152`+`r236/r237`), custom talent instance by id-4e9 | local repo static JS | **static_observed** | UI labels; not runtime inventory names; custom talent instances require runtime customTalentData for name/type |
| Equipment codec | `src/minesweeper_sdk/equipment_codec.py` (`i152/g286/P20`) | 1064 | encoded equipment itemType structural decode + catalog label attachment | local static JS formula | **static_observed** | not runtime-verified against live fixtures; only encoded equipment candidates |
| M16/M17 fixture evidence | `evidence/PROFILE_RUNTIME_FIXTURE_TEMPLATE.json`, `evidence/LIVE_VERIFIED/*` | n/a | template only; no stored redacted runtime payload fixtures for target inventory/equipment endpoints | repo evidence | template / metadata-only | cannot runtime-verify ID->name mappings |

No new runtime mapping source was found in local repo assets/evidence. No user data was collected.

## Phase 2 — Resolver architecture

Added unified, backward-compatible resolver in `src/minesweeper_sdk/profile_metadata.py`:

- `MetadataResolutionStatus`: `resolved|unresolved|unknown_category|unsupported_build|locale_unavailable|ambiguous_mapping`
- `InventoryMetadataResolution` (typed, JSON-safe via `to_dict()`): includes `input_id`, `category`, `display_name`, `build`, `locale`, `source/provenance`, `evidence_level/confidence`, `resolution_status`, `localization_key`, `notes`, `record/candidates`.
- Catalog guards: build/locale isolation, duplicate/conflict detection (`AMBIGUOUS_MAPPING`), no cross-build mixing (`query`/`resolve_*` return empty/unsupported when mismatched).
- Classification (`classify_inventory_item_category`): conservative static-observed hints for gem/equipment_part/arena_coin/token/essence/resource/custom_talent_instance/encoded_equipment_item_type_candidate/unknown.
- Resolution APIs:
  - `resolve_inventory_metadata(item_id, category=None, catalog=None, build=None, locale=None)`
  - `resolve_inventory_metadata_many(item_ids, ...)`
  - `resolve_decoded_equipment_metadata(decoded_or_item_type, ...)`
  - `MetadataCatalog.resolve_id/resolve_many/query/list_entity_types/records_for`

Safety behavior: never fabricates names; unknown/unsupported/ambiguous => no `display_name`; category conflicts and heuristic equipment-range ambiguity are explicit.

## Phase 3 — Equipment integration

- `resolve_inventory_metadata` routes equipment itemType candidates to `equipment_codec.resolve_equipment_item_type` (M14/M15 boundary preserved).
- Decoder is used only for encoded equipment candidates (`is_probably_encoded_equipment_item_type`/classifier). Non-equipment IDs are not structurally decoded as equipment names.
- Equipment resolution distinguishes type/rank (`type_name`, `rarity_name`) from item label (`rarity_type_name`); only label is exposed as resolved display name when available.
- Legacy/custom/perfect variants remain supported by existing decoder; unknown IDs keep raw values.
- No name inference from type/rarity/quality alone.

## Phase 4 — Catalog expansion

Catalog extended (same build/locale, additive only) with observed numeric-ID records from static UI mapping:

- `token` (51-58): generic "Minetoken" (`emc_token` locale key), explicitly marked medium confidence/generic label.
- `essence` (300-304): Green/Blue/Purple/Orange/Red essence.
- `resource` (15 Activity, 16 Honour points, 104 VIP coins, 110 USDT).

No guessed mappings added. No cross-build merge. Existing M13 records unchanged.

## Phase 5 — API / compatibility

- New exports: `MetadataResolutionStatus`, `InventoryMetadataResolution`, `resolve_inventory_metadata`, `resolve_inventory_metadata_many`, `resolve_decoded_equipment_metadata`, `classify_inventory_item_category`.
- Existing exports kept: `load_profile_metadata_catalog`, `MetadataCatalog/Record/Provenance`, equipment codec APIs, `classify_inventory_item_id` (equipment_codec, compat; now recognizes token/essence/resource).
- No breaking changes to old `profile_metadata.py` API.

## Phase 6 — Tests

Added `tests/unit/test_m18_inventory_equipment_metadata.py` covering:
- known IDs/provenance
- unknown IDs / unknown categories
- unsupported build / missing locale
- conflicting mappings / duplicate identical records
- ambiguous numeric ID / category conflict
- non-equipment inventory IDs
- legacy + custom/perfect equipment variants
- decoded-equipment resolver input forms
- batch resolution
- build/locale isolation
- static-label-not-runtime-verified assertion

Existing M13/M14/M15 tests still pass.

## Phase 7 — Docs

Updated:
- `docs/API_REFERENCE.md`
- `docs/QUICKSTART.md`
- `evidence/RUNTIME_PROFILE_EVIDENCE_GUIDE.md` (metadata notes section)

## Validation

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest -q tests/unit/test_m13_profile_metadata.py tests/unit/test_m14_inventory_equipment_schema.py tests/unit/test_m15_runtime_profile_evidence.py tests/unit/test_m18_inventory_equipment_metadata.py` | **36 passed** |
| `PYTHONPATH=src python -m pytest -q` | **261 passed, 1 skipped** |
| `PYTHONPATH=src python -m compileall -q src/minesweeper_sdk` | pass |
| `python -m ruff ...` | unavailable in environment (`No module named ruff`) |
| `mypy` | not run (known Termux/local mypy binary incompatibility in this environment) |

## Remaining blockers / limits

- No stored redacted runtime payload fixtures for `GetUserItemsWS`/`GetEquipmentDataWS`/custom-talent endpoints => cannot runtime-verify ID->item-name mapping or full payload semantics.
- Token IDs 51-58 only have generic static "Minetoken" label in en-1064; no per-ID distinct name evidence.
- Equipment itemType decode remains static-code-observed (build 1064), not runtime fixture-verified.
- Custom talent instance IDs (>=4e9) are instance-specific; no static name catalog.
- Catalog is build/locale specific (`1064/en`) only.
- No network/auth/account data used; no new mapping claims beyond local static evidence.
