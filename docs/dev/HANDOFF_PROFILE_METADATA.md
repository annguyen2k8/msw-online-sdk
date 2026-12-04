# Handoff: M13 Profile Metadata Discovery & Provenance

## Scope
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M13: `3ecafb4` (`feat(m12): extend profile API coverage with raw metadata preservation`)
- Milestone: M13 metadata discovery + provenance-backed catalog (only where evidence exists)
- Constraints respected: no live account/session use, no state-changing RPC, no auth/session/RPC recovery changes, no remote configured/pushed, preserved unrelated dirty `examples/auth/authenticated_quickstart.py`. Discovery used local repo assets/evidence only (`GET`/static analysis equivalent; no network).

## Phase 1 — Discovery (sources checked)

| Source | What was checked | Result | Evidence level |
|---|---|---|---|
| `assets/en-1064.js` (local bundled locale asset, build 1064) | `window.messages` localization keys/values for gems/equipment/parts/arena coins/talents/EMC tokens | Found concrete display-name mappings for static UI labels (see catalog stats) | **Observed** (static asset in repo; not runtime-verified against live API) |
| `assets/index-1064.js` (local bundled client, build 1064) | Key usage/cross-reference: `i("gem_"+...)`, `i("equipment_item_"+...)`, `i("equipment_parts_"+...)`, `r236/r237/r235`, `P19/P20/A22/A23/G20/G23/P23/P24/A29/T29` | Confirmed locale keys are used by equipment/gem rendering and ID lists exist for some categories; also shows encoded equipment `itemType` logic (`P20`/`P19`/`g285`) but no verifiable mapping to inventory API item IDs | **Observed** (static code evidence) |
| `protocol/controllers/GetEquipmentDataWS.json`, `GetUserItemsWS.json`, `GetCustomTalentsDataWS.json` etc. | Response schema/field evidence | `GetEquipmentDataWS` has runtime-response-verified top-level field names only; internal item structures unverified. `GetUserItemsWS`/custom talent detail are static-derived/observed callsites only; no name fields. | **Verified** for top-level `GetEquipmentDataWS` names; **Observed/Static-derived** for others |
| `discovery/ws_controller_callsites.json` | Runtime/static callsite payload shapes | Confirmed observed keys (`items,eq,userCoins,...`, `availableEqItems,slots,...`, `customTalentData,...`) but no display-name fields | **Observed** |
| `evidence/LIVE_VERIFIED/raw_capture_redacted.json` | Live captured payloads for profile-relevant endpoints | No `GetUserItemsWS`/`GetEquipmentDataWS`/custom-talent payloads present; no name metadata captured | **No evidence** |
| `protocol/RESPONSE_SCHEMAS.json`, `discovery/FEATURE_MAP.json`, `docs/reports/*` | Catalog/metadata hints | No item/equipment display-name catalog | **No evidence** |
| Homepage/static asset references (repo copy context) | `en-1064.js`/`index-1064.js` present as bundled assets | Assets are local repo copies; no new network fetch performed | **Observed provenance** |

### Data flow / semantics traced
- **Client rendering (static, build 1064):**
  - Gem name: `i("gem_"+gemId)` (index-1064.js). IDs observed in `G23 = ["2","3","1","4","5","6","7","8","9","10"]`.
  - Equipment part name: `i("equipment_parts_"+partId)`; IDs in `P23/P24` etc.
  - Arena coin name: `i("arena_coins_"+coinId)`; IDs in `A29`.
  - Equipment type label: `i("equipment_item_"+type)` where `type` is 0-4.
  - Rarity+type label: `i("equipment_item_"+rarity+"_"+type)` (observed in `r237`).
  - Equipment image/type: `r236` uses `t.type`/`t.rarity`; encoded item object parsed by `i152` from `itemType` (`P20`/bitfields/gems). `i154/g285/P19` produce compact codes/names fragments for perfect/custom items, but this is **not** a verified mapping for API inventory `itemType` IDs and includes encoded semantics not validated against live payloads.
- **API -> SDK (M12):** `GetUserItemsWS`/`GetEquipmentDataWS` raw payloads preserved in typed wrappers (`raw_payload`/`extra`), but no name resolution because no verified mapping source.

## What was verified vs not verified

### Verified (safe to claim)
- Local bundled assets contain static locale labels for gem/parts/coins/equipment type+rarity/talent names (build 1064, en).
- `GetEquipmentDataWS` top-level field names are runtime-response-verified by protocol evidence; internal item structure is not.

### Observed (usable with caution)
- Locale key -> display-name mappings extracted from `assets/en-1064.js` (build-specific, locale-specific).
- Key usage patterns in `assets/index-1064.js` for those locale keys.
- ID lists (`G23/P23/A29/T29/...`) in bundle.

### Not verified / unresolved (blockers)
- **Inventory/equipment instance name mapping from API payloads**: `GetUserItemsWS.items` / `GetEquipmentDataWS.availableEqItems/slots` internal schemas and the meaning of `itemType` IDs in real API payloads are not fully verified. The bundle contains encoded item logic (`i152/i154/P19/P20`) but applying it to API IDs would be an inference without captured API fixtures proving the same encoding/domain.
- **Equipment display names per concrete inventory item**: cannot be safely resolved from API responses with current evidence.
- **Custom talent field semantics/names beyond static talent labels**: endpoint schema not fully verified.
- **Locale/version portability**: catalog is only for build `1064`, locale `en`. No other build/locale extracted.
- **Live endpoint metadata source**: no public/read-only endpoint found in repo evidence that returns item/equipment name catalog.

## Phase 2 — Implementation (evidence-bounded)

Implemented a static, provenance-documented metadata catalog + safe lookup API. No fabricated ID->name mapping for unknown inventory item types.

### New files
- `src/minesweeper_sdk/data/profile_metadata_catalog.en-1064.json` — generated catalog (from local assets only).
- `src/minesweeper_sdk/data/__init__.py` — package data marker.
- `src/minesweeper_sdk/profile_metadata.py` — loader/models/lookup API.
- `tests/unit/test_m13_profile_metadata.py` — M13 tests.

### Changed files
- `src/minesweeper_sdk/__init__.py` — exports `MetadataCatalog`, `MetadataProvenance`, `MetadataRecord`, `load_profile_metadata_catalog`.
- `pyproject.toml` — package data includes `data/*.json`.
- `docs/API_REFERENCE.md`, `docs/QUICKSTART.md` — M13 catalog/limits docs.

### Catalog contents (actual)
- Build: `1064`
- Locale: `en`
- Total records: `145`
- By entity type: `arena_coin=11`, `arena_coin_short=11`, `equipment_type=5`, `equipment_item_name=35`, `equipment_part=13`, `equipment_rarity=7`, `gem=10`, `talent_name=51`, `emc_token_name=2`
- Provenance: SHA256 + byte sizes recorded for `assets/en-1064.js` and `assets/index-1064.js`; generation method and constraints embedded.

### Safety behavior
- `lookup_*` returns `MetadataRecord | None`; unknown IDs return `None`.
- No name guessing/decoding for encoded inventory `itemType` IDs.
- Catalog does not overwrite/replace raw payloads.
- No network/auth/RPC side effects.

## Phase 3 — Tests & Validation

Commands run (repo root):

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest tests/unit/test_m13_profile_metadata.py -q` | **8 passed** |
| `PYTHONPATH=src python -m pytest -q` | **210 passed, 1 skipped** |
| `PYTHONPATH=src python -m ruff --version` | unavailable (`No module named ruff`) |
| `mypy` (changed modules) | not rerun; known Termux env blocker from M12 (`ast_serialize.abi3.so` / `PyExc_TypeError` dlopen failure under mypy 2.4.1) |

Skipped test (pre-existing opt-in): `tests/integration/test_auth_live_optin.py:17` - `MSW_TEST_USERNAME and MSW_TEST_PASSWORD not set`.

## Git / Handoff

- `git status` before M13: dirty only `examples/auth/authenticated_quickstart.py` (preserved, not staged/committed).
- M13 commit includes only M13 files (code/data/docs/tests/handoff/pyproject export). 
- No remote configured/changed; no push.

## Limitations / Next Steps
- To safely resolve **inventory item/equipment instance names**: capture redacted real fixtures for `GetUserItemsWS` and `GetEquipmentDataWS` (and optionally `GetCustomTalentsDataWS/GetCustomTalentDetailDataWS`) from an authorized test session; record endpoint/build/timestamp; then map observed `itemType`/slot structures to bundle decoding logic with fixture-backed tests.
- Add locale/build-aware catalog selection (`en/vi/...`, future builds) only when corresponding assets/fixtures are captured with provenance.
- Consider exposing an explicit "unresolved metadata" helper in profile/equipment wrappers only after instance-ID decoding is evidence-backed.
- Mypy/ruff still need a clean non-Termux/binary-compatible environment.
