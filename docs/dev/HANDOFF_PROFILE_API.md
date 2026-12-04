# Handoff: M12 Profile API Coverage Audit & Extension

## Scope
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- Base HEAD before M12 work: `155bede` (`fix(transport): retry build discovery with neutral user agent`)
- Milestone: M12 audit + extend profile API coverage (item/equipment/profile metadata exposure, raw preservation, backward compatibility)
- Constraints respected: no live account/session use, no state-changing RPC, no auth/session/RPC recovery changes, no remote configured/pushed, preserved unrelated dirty `examples/auth/authenticated_quickstart.py`.

## Phase 1 — Audit Findings

### Audited surfaces
- Controllers/schemas: `GetUserDetailDataWS`, `GetUserInfoWS`, `GetUserItemsWS`, `GetEquipmentDataWS`, `GetTalentsDataWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS`, `GetMercySystemWS`, `GetSkillPointsTableWS`, `GetTalentPointsTableWS`, `GetSessionsWS`, `GetWalletDataWS`, `UpdateProfileWS` (sensitive, not exposed as mutating API).
- SDK code: `client.py`, `models.py`, `domains/player.py`, `domains/equipment.py`, `domains/account.py`, `stats.py`, `schemas/loader.py`, `__init__.py` exports, docs/examples/tests.
- Evidence sources: `protocol/controllers/*.json`, `protocol/RESPONSE_SCHEMAS.json`, `src/minesweeper_sdk/_protocol_data/protocol/RESPONSE_SCHEMAS.json` (same content), `discovery/ws_controller_callsites.json`, `discovery/FEATURE_MAP.json`, existing tests.

### Data flow trace (response -> parser/model -> public API)
| Endpoint | Response evidence | SDK parsing/model before M12 | Public API before M12 | Status |
|---|---|---|---|---|
| `GetUserDetailDataWS` | Runtime-response-verified top-level fields: `popupRandId,user,userStat,seasonUserStat,tokensUsed,timeResults,effResults,noUserStatExp,arenaResults,allTalentPoints,customTalentData`; user has verified `id,username,country,info,deletedBy,eliteAt,online,fromMobile` (`protocol/controllers/GetUserDetailDataWS.json`, callsites show two shapes) | `client.get_player_profile` built `PlayerProfile` from known fields only | `PlayerProfile` typed; missing `popup_rand_id`, missing `raw_payload`, unknown fields dropped | **Partial / data loss risk for unknown fields** |
| `GetUserInfoWS` | Runtime-response-verified `user{id,username,country}` | `account.get_user_info` returned `user` dict or payload dict | `dict[str, Any] | None` | **Partial / untyped** |
| `GetUserItemsWS` | Static-derived schema, no field list; callsites show `userId,userCoins,items,eq,tokensUsed,ct,customTalentData` and another shape with `userCoins,items` | `EquipmentService.get_user_items` mapped known keys to `UserItemsInventory` | `UserItemsInventory` typed but no `extra/raw_payload`; item internals `Any` | **Partial; item/equipment names unverified** |
| `GetEquipmentDataWS` | Runtime-response-verified top-level names only: `userStat,availableEqItems,slots,refreshment,actualBoosts,bonuses,eliteAdded` | Returned raw dict | `dict[str, Any] | None` | **Partial / untyped; internal item structures unverified** |
| `GetTalentsDataWS` | Runtime-response-verified response but no field list in schema; callsite shows `userExp,userItems,hpValue,userTalents,talentPoints,nextExp,resetPrice,isFreeResetAvailable,mercySystem` | Returned raw dict | `dict[str, Any] | None` | **Observed-only fields, unverified schema** |
| `GetCustomTalentsDataWS` | Static-derived; callsites show `userItems,userCt,customTalentData,maxSlots,sales` and `userCt,customTalentData,sales,user,estPrice` | Returned raw dict | `dict[str, Any] | None` | **Observed-only/untyped** |
| `GetCustomTalentDetailDataWS` | Static-derived; callsite shows `talent,logs,userData,trade,estPrice,inUse` | Returned raw dict | `dict[str, Any] | None` | **Observed-only/untyped** |
| `GetEqQualityWS` | Static-derived; callsite shows `eqQuality` | Wrapped in `EquipmentQualityInfo(eq_quality)` | Typed wrapper, no raw/extra | **Partial; quality name mapping unverified** |
| `GetMercySystemWS` | Runtime-response-verified `mercySystem` | Returned raw dict | `dict[str, Any] | None` | **Partial/untyped but raw preserved by dict return** |
| `GetSkillPointsTableWS` | Static-derived; callsite shows `type,result` | `SkillPointsTable` with `extra` | Typed | **Adequate for observed shape** |
| `GetTalentPointsTableWS` | Runtime-response-verified `expToTp` | Returned raw dict | `dict[str, Any] | None` | **Partial/untyped but raw preserved by dict return** |
| `GetSessionsWS` / `GetWalletDataWS` | Static-derived | Typed models with `extra/to_dict` | Typed | **Adequate** |

### Missing/insufficient evidence (no fabrication)
- **Item names/equipment names**: no verified mapping found in protocol schemas, discovery artifacts, evidence, docs, tests, or SDK code. `availableEqItems`, `items`, `eq`, `customTalentData` structures are observed/unverified; IDs/counts may be present but names are not reliable.
- **Internal schemas**: `GetUserItemsWS` fields, `GetEquipmentDataWS` internal slot/item structures, `GetTalentsDataWS` full schema, custom talent structures, eqQuality value semantics - not verified enough for strict typing.
- **Profile raw JSON fields**: previously some unknown fields were dropped by `PlayerProfile` construction.

## Phase 2 — Implementation

### Design decisions
- **Preserve raw payloads**: added `raw_payload` (and `extra` where appropriate) to profile/equipment/inventory models; parse known fields but keep full source dict.
- **Typed accessors where evidence exists**: added `UserProfileSummary`, `EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`; extended `PlayerProfile` with `popup_rand_id`, `extra`, `raw_payload`.
- **Backward compatibility**: `UserProfileSummary` supports dict-like access and equality with legacy user dict subset; `EquipmentSnapshot/TalentsSnapshot/CustomTalentsSnapshot/CustomTalentDetail` provide dict-like access/`to_dict()` over preserved payload; `EquipmentQualityInfo.to_dict()` and `UserItemsInventory.to_dict()` keep historical key shape; existing dict-return endpoints (`get_talent_points_table`, `get_mercy_system`) still return dicts.
- **No fabrication**: no item/equipment name mapping added. Docs/tests explicitly state IDs/raw structures only when unverified.
- **No unsafe changes**: no auth/session/RPC recovery changes; no state-changing endpoints added.

### Code changes
- `src/minesweeper_sdk/models.py`: extended `PlayerProfile`; added `UserProfileSummary`, `ItemReference`, `EquipmentSlot`, `EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`; dict-like/backward-compatible accessors and raw preservation.
- `src/minesweeper_sdk/client.py`: `get_player_profile` now preserves `popup_rand_id`, unknown top-level/user fields in `extra`, and full `raw_payload`.
- `src/minesweeper_sdk/domains/equipment.py`: typed snapshots/wrappers for equipment/talents/custom talents; `UserItemsInventory`/`EquipmentQualityInfo` now retain `extra/raw_payload`; raw dicts preserved.
- `src/minesweeper_sdk/domains/account.py`: `get_user_info` returns `UserProfileSummary` with raw payload and dict-like backward compatibility.
- `src/minesweeper_sdk/__init__.py`, `src/minesweeper_sdk/domains/__init__.py`: export new models.
- `docs/API_REFERENCE.md`, `docs/QUICKSTART.md`: document M12 profile/inventory metadata behavior and limitations.
- `tests/unit/test_m12_profile_api.py`: new unit tests for raw/unknown preservation, dict compatibility, no fabricated names.
- `tests/integration/test_player_profile.py`: added raw/unknown preservation integration assertion.

## Phase 3 — Tests & Validation

Commands run (repo root, with `PYTHONPATH=src` where needed):

| Command | Result |
|---|---|
| `PYTHONPATH=src python -m pytest tests/unit/test_m12_profile_api.py -q` | **5 passed** |
| `PYTHONPATH=src python -m pytest tests/integration/test_player_profile.py tests/unit/test_v060_full_coverage.py tests/unit/test_v070_models_and_events.py tests/integration/test_player_stats_and_batch.py -q` | **11 passed** (after compat fixes) |
| `PYTHONPATH=src python -m pytest -q` | **202 passed, 1 skipped** |
| `PYTHONPATH=src python -m ruff --version` | unavailable (`No module named ruff`) |
| `PYTHONPATH=src python -m mypy ...` (changed modules) | **blocked by environment**: mypy 2.4.1 internal ImportError loading `ast_serialize.abi3.so` (`PyExc_TypeError` dlopen failure) on Termux; not caused by patch |

Skipped test: `tests/integration/test_auth_live_optin.py:17` - `MSW_TEST_USERNAME and MSW_TEST_PASSWORD not set` (pre-existing opt-in).

## Git / Handoff

- `git status` before work: `main...origin/main [ahead 1]`, dirty `examples/auth/authenticated_quickstart.py` only.
- Preserved dirty file: `examples/auth/authenticated_quickstart.py` (**not staged/committed**).
- M12 files intended for commit: code/models/domains/exports/docs/tests/handoff listed in this report.
- No remote configured/changed; no push.

## Remaining Limitations / Next Steps
- Item/equipment **display names and semantic metadata mappings** remain unverified; SDK preserves IDs/raw structures only. To resolve safely: capture/redact real response fixtures for `GetUserItemsWS`, `GetEquipmentDataWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS` from authorized test sessions and add provenance-documented fixtures before adding name mappings.
- `GetTalentsDataWS` full schema is not protocol-verified; wrapper is raw-preserving and dict-compatible.
- Mypy unusable in current Termux env due native extension incompatibility; run mypy/ruff in a clean CI/dev env.
