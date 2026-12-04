# Handoff: Complete Profile API Coverage (M19)

## Verified repository state (pre-change)
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Git root: same
- Branch: `main`
- HEAD before M19: `6cb90ce` (`feat(m18): add inventory and equipment metadata resolver`)
- Dirty before M19 (preserved, not staged): `M examples/auth/authenticated_quickstart.py`
- No push. No auth/session/credential access. No authenticated RPC. No account-data collection.

## Scope
Targeted profile endpoints (required): `GetUserDetailDataWS`, `GetUserInfoWS`, `GetUserItemsWS`, `GetEquipmentDataWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS`, `GetTalentsDataWS`, `GetMercySystemWS`, `GetTalentPointsTableWS`, `GetSkillPointsTableWS`.

Additional profile-related read endpoints discovered and audited (no unsafe exposure): `GetSessionsWS`, `GetWalletDataWS`, `GetSocialAccountsWS` (SENSITIVE by safety heuristic; not wrapped), `FetchUserStatTableWS` (already wrapped as `fetch_best_players`), `FetchUserWorthTableWS`, `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`, `UpdateProfileWS`/`TerminateSessionWS` (state-changing/sensitive; not wrapped).

## Endpoint coverage matrix

| Endpoint | Protocol req/resp evidence | SDK API (M19) | Model/wrapper | Raw/unknown preserved | Notes |
|---|---|---|---|---|---|
| GetUserDetailDataWS | req object `popupRandId,userId` (runtime-observed). resp runtime-response-verified top-level fields incl. `user{id,username,country,info,deletedBy,eliteAt,online,fromMobile}` + profile/stat/talent fields | `client.get_player_profile()` / `client.player.get_profile()` | `PlayerProfile` | yes (`extra`, `raw_payload`) | no new schema claims beyond verified top-level |
| GetUserInfoWS | req `userId` runtime-observed. resp runtime-response-verified `user{id,username,country}` | `client.account.get_user_info()` | `UserProfileSummary` (dict-like compat) | yes | unknown user/payload fields preserved |
| GetUserItemsWS | req `userId` static-derived. resp static-derived/no field map | `client.equipment.get_user_items()` | `UserItemsInventory` | yes | item names/structure not fabricated |
| GetEquipmentDataWS | req null runtime-observed. resp runtime-response-verified top-level field names only | `client.equipment.get_equipment_data()` | `EquipmentSnapshot` (dict-like compat) | yes | internal slot/item structure remains unverified |
| GetCustomTalentsDataWS | req `userId` static-derived. resp static-derived | `client.equipment.get_custom_talents_data()` | `CustomTalentsSnapshot` | yes | dynamic/nested fields preserved |
| GetCustomTalentDetailDataWS | req `talentId` static-derived. resp static-derived | `client.equipment.get_custom_talent_detail()` | `CustomTalentDetail` | yes | no semantic guessing |
| GetEqQualityWS | req null static-derived. resp static-derived | `client.equipment.get_equipment_quality()` | `EquipmentQualityInfo` | yes (`extra`,`raw_payload`) | quality mapping semantics not runtime-verified |
| GetTalentsDataWS | req null runtime-observed. resp runtime-response-verified (no field map) | `client.equipment.get_talents_data()` | `TalentsSnapshot` | yes | full schema still unverified |
| GetMercySystemWS | req null runtime-observed. resp runtime-response-verified `mercySystem` | `client.equipment.get_mercy_system()` | `MercySystemSnapshot` (dict-like compat) | yes | **M19 change**: now typed snapshot but keeps dict-like/raw behavior |
| GetTalentPointsTableWS | req null runtime-observed. resp runtime-response-verified `expToTp` | `client.equipment.get_talent_points_table()` | `TalentPointsTableSnapshot` (dict-like compat) | yes | **M19 change**: typed snapshot, compat dict access |
| GetSkillPointsTableWS | req object `type` static-derived. resp static-derived | `client.equipment.get_skill_points_table()` | `SkillPointsTable` | yes (`raw_payload` added) | type/result observed only |
| GetSessionsWS | req null static-derived. auth/account, PublicReadOnly safety class but requires auth session in wrapper | `client.account.get_sessions()` | `UserSessionRecord` | partial (known fields + extra) | existing; not target but profile-related |
| GetWalletDataWS | req null static-derived | `client.account.get_wallet_data()` | `WalletSummary` | partial (typed fields) | existing; not target but profile-related |
| FetchUserWorthTableWS | table query static-derived | `client.leaderboards.fetch_user_worth_table()` | `TablePage` | table rows/initData preserved | **M19 addition** (profile/leaderboards related) |
| FetchUserResultMyTableWS | table query static-derived | `client.leaderboards.fetch_user_result_my_table()` | `TablePage` | preserved | **M19 addition** |
| FetchUserResultNewsTableWS | table query static-derived | `client.leaderboards.fetch_user_result_news_table()` | `TablePage` | preserved | **M19 addition** |

Not exposed as read APIs (audited): `GetSocialAccountsWS` classified SENSITIVE by current safety heuristic (`SocialAccount` substring); `UpdateProfileWS`/`TerminateSessionWS`/`UnlinkSocialAccountWS`/talent-reset-save-upgrade-buy/exchange etc. are state-changing or sensitive.

## Code changes (M19)
- `src/minesweeper_sdk/models.py`: added `MercySystemSnapshot`, `TalentPointsTableSnapshot` (dict-like/raw-preserving, backward compatible).
- `src/minesweeper_sdk/domains/equipment.py`: `get_mercy_system()` / `get_talent_points_table()` now return typed snapshots; `get_skill_points_table()` preserves `raw_payload`.
- `src/minesweeper_sdk/domains/leaderboards.py`: added `fetch_user_worth_table()`, `fetch_user_result_my_table()`, `fetch_user_result_news_table()`.
- `src/minesweeper_sdk/__init__.py`, `src/minesweeper_sdk/domains/__init__.py`: exported new snapshots.
- `docs/API_REFERENCE.md`: updated profile/equipment/leaderboards API docs.
- `tests/unit/test_m19_profile_api_coverage.py`: M19 coverage/compat/raw-preservation/safety/export tests.
- `docs/dev/HANDOFF_COMPLETE_PROFILE_API_COVERAGE.md`: this handoff.

## Backward compatibility / safety
- Old dict-style access preserved for `MercySystemSnapshot` / `TalentPointsTableSnapshot` (`__getitem__`, `get`, `keys`, `items`, `__eq__` with dict payload).
- No M12-M18 public names removed.
- No metadata resolver behavior changed; no static labels promoted to runtime facts.
- No login/2FA/session/credential reads/writes, no authenticated RPC, no transactions/side effects.

## Evidence classification
- Runtime-response-verified (protocol metadata): top-level response fields for `GetUserDetailDataWS`, `GetUserInfoWS`, `GetEquipmentDataWS`, `GetMercySystemWS` (`mercySystem`), `GetTalentPointsTableWS` (`expToTp`), `GetTalentsDataWS` (response verified but no field map).
- Static-derived / observed only: `GetUserItemsWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS`, `GetSkillPointsTableWS`, `FetchUserWorthTableWS`, `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`, `GetSessionsWS`, `GetWalletDataWS`.
- Sensitive/state-changing (not exposed): `GetSocialAccountsWS`, `UpdateProfileWS`, `TerminateSessionWS`, etc.

## Validation
- `PYTHONPATH=src python -m pytest -q tests/unit/test_m12_profile_api.py tests/unit/test_m19_profile_api_coverage.py tests/integration/test_v030_expansion.py tests/integration/test_ecosystem_domains.py tests/unit/test_v060_full_coverage.py` => **14 passed** (after one test adjusted to actual safety heuristic for `UpdateProfileWS`: SENSITIVE).
- `PYTHONPATH=src python -m pytest -q` => **265 passed, 1 skipped**.
- `PYTHONPATH=src python -m compileall -q src/minesweeper_sdk` => pass.
- `python -m ruff ...` => unavailable (`No module named ruff`).
- `python -m mypy --version` reports `mypy 2.4.1 (compiled: no)` but full static run not executed in this Termux environment due known prior binary/runtime incompatibility risk; no mypy claim of pass/fail.

## Unresolved issues / M20 suggestions
- No stored redacted runtime payload fixtures for profile inventory/equipment/custom-talent endpoints; nested schemas remain unverified.
- `GetTalentsDataWS` runtime-verified response exists but no field-level map in protocol metadata; needs fixture-backed field contract.
- `GetSocialAccountsWS` is profile-related but currently classified SENSITIVE by name heuristic; only expose with explicit safety policy decision.
- Table endpoints (`FetchUserWorthTableWS` / `FetchUserResultMyTableWS` / `FetchUserResultNewsTableWS`) need runtime fixtures to document param/row semantics.
- Consider M20: user-supplied redacted fixture ingestion for these endpoints -> schema contracts + decoder/name-mapping verification only where evidence exists.
