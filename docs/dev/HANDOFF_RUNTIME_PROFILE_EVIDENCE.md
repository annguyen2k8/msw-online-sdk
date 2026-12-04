# Handoff: M15 Runtime Profile Evidence & Equipment Decoder Validation

## Scope
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M15: `23058d8` (`feat(m14): add observed equipment itemType decoder and schema handoff`)
- Milestone: M15 independent validation of M14 equipment decoder against available evidence
- Constraints respected: no login, no session/credential file access, no side-effect RPC/transactions, no personal data collection, no remote configured/pushed. Preserved unrelated dirty `examples/auth/authenticated_quickstart.py` (not staged/committed).

## 1) Evidence collection (separate by type)

### Runtime evidence (live)
- **None found for target endpoints.** Checked:
  - `evidence/LIVE_VERIFIED/raw_capture_redacted.json` (4 captures, no `GetUserItemsWS`/`GetEquipmentDataWS`/`GetCustomTalentsDataWS`/`GetEqQualityWS`/`availableEqItems`/`tokensUsed`/`actualBoosts`/`eqQuality` markers)
  - `evidence/LIVE_VERIFIED/selective_verification_redacted.json` (contains only GetAllEventsWS/GetGuidesWS/GetHofTableWS/GetHelpPageWS/GetRulesWS/GetAllChampionshipsWS results)
  - other `evidence/LIVE_VERIFIED/*` files are headers/sitemap/homepage/socket handshake only
- Therefore **no runtime verification** can be claimed for itemType/eq/availableEqItems/actualBoosts semantics.

### Static-code-derived evidence (build 1064, local assets)
- `assets/index-1064.js`:
  - `i152` decoder, `i153/i154` encoder/code helpers, `g286` rarity formula, `P20` base (`2205*21*21*21*15*11`).
  - `i178` equipment range: `+t>=550 && +t<4e9`.
  - category ID lists: `G23` gems 1-10, `P23/P24` parts, `A29` arena coins 40-50, `T28` tokens 51-58, `T29` talents, etc.; `A22` special ascended IDs.
  - `GetUserItemsWS` consumer (`r170`): destructures `{userId,items,eq,tokensUsed,ct,customTalentData}`; iterates `items` keys by known category IDs and also pushes equipment items via `g224(items,eq)` (`i178` filter + `i152` decode) and custom talents via `g260`.
  - `GetEquipmentDataWS` consumer (`r20`): destructures verified top-level fields; uses `userStat.eq` indexed 0-4 as itemType values (`i152`), `availableEqItems` via `g224` (itemType->count filtered by `i178`), `slots` entries with `id,itemType,price,gemType,isSold,isLocked,perfectItemType`, `refreshment.refreshesAt/refreshPrice/refreshments`, `actualBoosts[itemType]` timestamp checks.
- `assets/en-1064.js`: label keys used by M13 (cross-reference only).

### Evidence not available
- No redacted real runtime payloads for target endpoints.
- No live endpoint metadata proving field semantics beyond static client behavior.

## 2) Validation by context (M14 hypotheses)

| Context | Hypothesis (M14) | Evidence | Result | Evidence level | Notes |
|---|---|---|---|---|---|
| `GetUserItemsWS.items` | keys may include encoded equipment itemType; category IDs also possible | Static r170/g224/g290 only | **Not runtime-verified**. Static code supports mixed categories; decoder must not decode known non-equipment IDs. | observed (static) / runtime unknown | Needs redacted runtime fixture |
| `GetUserItemsWS.eq` | slot-indexed eq values are itemType | Static r20/g68/g288/g224 use slot indexes 0-4 and pass values to i152 | **Not runtime-verified**. Static-observed only. | observed (static) / runtime unknown | No fixture |
| `GetEquipmentDataWS.availableEqItems` | itemType->count map of equipment | Static g224 iterates keys and decodes when `i178` | **Not runtime-verified**. Static-observed. | observed (static) / runtime unknown | No fixture |
| `actualBoosts` | keyed by itemType with timestamp-like expiry | Static r20 stores map; r76/g290 read `this.a37[s.itemType] > Date.now()` | **Partially observed statically** (keyed by itemType, compared as timestamp) but **not runtime-verified**. | observed (static) / runtime unknown | Value semantics timestamp-like only by static usage |
| `slots[]` | shop slot structure | Static r76/r77 uses `id,itemType,price,gemType,isLocked,isSold,perfectItemType` | **Observed static** only. | observed (static) | No runtime fixture |
| `GetEqQualityWS.eqQuality` | quality metadata map | callsite/schema only | **Unknown semantics**. | static-derived/unknown | No runtime fixture |
| Custom talents (`ct`,`customTalentData`) | IDs/associations | r170/g260/r158/r20 callsites | **Unknown semantics**. | observed/static-derived low | No runtime fixture |

## 3) Decoder M14 validation / changes

### Bugs/risks found
- **Over-decode / false-positive risk:** M14 `decode_equipment_item_type()` structurally decoded *any integer*, including known non-equipment category IDs (gems/parts/coins/tokens) and ambiguous small integers (<550), producing misleading `type_id/rarity/quality` etc. even when `is_encoded_equipment` was false.

### Fix (conservative, backward-safe shape)
- `src/minesweeper_sdk/equipment_codec.py`: `decode_equipment_item_type()` now returns an explicit unclassified result when value is not an observed equipment candidate (`i178` range / known non-equipment IDs excluded). No structural semantics fabricated for non-candidates.
- Added `encoding_variant="unclassified_not_equipment_item_type"` for this case.
- Resolver remains safe (`None` names, explicit unresolved reason).
- No network/auth added. No API rename/breaking signature change.

### What remains unverified
- Decoder formula correctness on real runtime API values (no fixtures).
- Whether all runtime contexts use same encoding.
- prop/gem/upgrade semantic names.
- eqQuality/custom talent semantics.

## 4) Fixture/provenance artifacts
- Added `evidence/PROFILE_RUNTIME_FIXTURE_TEMPLATE.json` (schema-neutral redaction template; **not** a runtime-verified fixture).
- No LIVE_VERIFIED runtime fixture added (none available).

## 5) Tests & Validation

Commands run:

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest tests/unit/test_m15_runtime_profile_evidence.py tests/unit/test_m14_inventory_equipment_schema.py tests/unit/test_m13_profile_metadata.py tests/unit/test_m12_profile_api.py -q` | **27 passed** |
| `PYTHONPATH=src python -m pytest -q` | **224 passed, 1 skipped** |
| `PYTHONPATH=src python -m ruff --version` | unavailable (`No module named ruff`) |
| `mypy` | not rerun; known Termux blocker (`ast_serialize.abi3.so` dlopen `PyExc_TypeError`, mypy 2.4.1) |

Skipped (pre-existing opt-in): `tests/integration/test_auth_live_optin.py:17`.

## 6) Git / handoff
- `git status` before M15: only dirty `examples/auth/authenticated_quickstart.py` (preserved).
- M15 commit contains only M15-scoped files.
- No remote configured/changed; no push.

## Blockers / Next steps
- **Blocker:** missing redacted runtime fixtures for `GetUserItemsWS` and `GetEquipmentDataWS` (and optionally `GetEqQualityWS`, custom talents). Without them, runtime correctness of decoder remains unproven.
- Next: user may provide redacted payloads using `evidence/PROFILE_RUNTIME_FIXTURE_TEMPLATE.json`; then add fixture-backed tests per context (items/eq/availableEqItems/actualBoosts/slots), mark evidence levels precisely, and only then promote decoder claims.
- Keep conservative decode behavior until runtime fixtures confirm ambiguous ranges/contexts.
