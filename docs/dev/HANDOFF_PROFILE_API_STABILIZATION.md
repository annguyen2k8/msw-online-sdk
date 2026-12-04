# Handoff: Profile API Stabilization & Documentation (M21)

## Verified repository state (pre-commit)
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Git root: same
- Branch: `main`
- HEAD before M21 commit: `06bcba1` (`feat(m20): integrate profile data with provenance`)
- Dirty before M21 (preserved, not staged): `M examples/auth/authenticated_quickstart.py` (unrelated/local)
- No push. No login/2FA. No session/credential read/write. No authenticated RPC. No account-data capture.

## M12–M21 overview (evidence-backed)
- **M12 (profile API extension):** typed/raw-preserving profile/equipment/talent/inventory wrappers; unknown-field/raw-payload preservation; backward-compatible dict-like access where needed.
- **M13 (profile metadata provenance):** bundled static-observed catalog `data/profile_metadata_catalog.en-1064.json` (build 1064/en, local assets) + safe lookup APIs.
- **M14 (equipment codec):** observed static build-1064 `itemType` decoder/resolver with conservative classification; no runtime fixture proof.
- **M15 (runtime evidence audit):** confirmed missing redacted runtime profile fixtures in repo; added evidence template/guidance; no runtime verification claims.
- **M16 (evidence pipeline):** local-only redacted fixture import/validation/redaction/report API; no login/network/capture/auto-verify.
- **M17 (schema verification):** local schema contracts/drift comparison from user-supplied fixtures/protocol metadata; no auto model updates.
- **M18 (metadata resolver):** unified inventory/equipment metadata resolution with explicit statuses, build/locale guards, ambiguity handling, and static-observed catalog expansion.
- **M19 (profile API coverage):** completed safe profile endpoint wrappers/exports for target endpoints; preserved raw/unknown fields; kept sensitive/state-changing endpoints unexposed.
- **M20 (profile integration):** pure-data `integrate_profile_data(...)` combining existing snapshots with provenance, explicit missing/null/unknown/unresolved/conflict states, no mutation, no fabrication/canonical guessing.
- **M21 (stabilization/docs):** audited public exports/docs/examples/packaging; made minimal evidence-backed fixes (module `__all__`, doc clarification, runnable local examples, examples index); validated tests/compile/build/import.

## Final public/stable surface (profile/metadata/evidence/integration)
### Profile models/wrappers
- `PlayerProfile`, `UserProfileSummary`, `UserItemsInventory`, `EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`, `MercySystemSnapshot`, `TalentPointsTableSnapshot`, `SkillPointsTable`, `EquipmentQualityInfo`, `TablePage`.
- Compatibility: dict-like/raw-preserving behavior retained where previously exposed (`UserProfileSummary`, `EquipmentSnapshot`, `TalentsSnapshot`, `CustomTalentsSnapshot`, `CustomTalentDetail`, `MercySystemSnapshot`, `TalentPointsTableSnapshot`).

### Wrappers/endpoints (read-only, evidence-bounded)
- Player/account: `client.get_player_profile*`, `client.player.*`, `client.account.get_user_info/get_sessions/get_wallet_data`.
- Equipment/talents/inventory: `get_equipment_data`, `get_talents_data`, `get_talent_points_table`, `get_mercy_system`, `get_equipment_quality`, `get_user_items`, `get_custom_talents_data`, `get_custom_talent_detail`, `get_skill_points_table`.
- Related profile/leaderboard tables: `fetch_user_worth_table`, `fetch_user_result_my_table`, `fetch_user_result_news_table`.

### Metadata/codec (static-observed, local)
- Catalog: `load_profile_metadata_catalog`, `MetadataCatalog/Record/Provenance`, `MetadataResolutionStatus`, `InventoryMetadataResolution`.
- Resolver: `resolve_inventory_metadata`, `resolve_inventory_metadata_many`, `resolve_decoded_equipment_metadata`, `classify_inventory_item_category` (alias for profile metadata classifier).
- Equipment codec: `decode_equipment_item_type`, `resolve_equipment_item_type`, `is_probably_encoded_equipment_item_type`, `classify_inventory_item_id`, `EquipmentItemTypeDecoded/Resolution`.

### Evidence/schema pipeline (local-only)
- `minesweeper_sdk.evidence_pipeline` import/redaction/validation/report APIs, schema contract/drift APIs (`observe_payload_schema`, `build_schema_contract_from_fixture`, `compare_schema_contracts`, inventory helpers, save/load).

### Integration (pure-data)
- `integrate_profile_data` + `IntegratedProfile/Field/InventoryItem/EquipmentSlot`, `ProfileSourceRef/FieldProvenance/Conflict`, `ProfileValueState`, evidence-label constants.

## Endpoint coverage & evidence classification (profile-related)
- **Runtime-response-verified top-level (protocol metadata):** `GetUserDetailDataWS`, `GetUserInfoWS`, `GetEquipmentDataWS` (top-level field names), `GetTalentsDataWS` (response verified, no field map), `GetMercySystemWS` (`mercySystem`), `GetTalentPointsTableWS` (`expToTp`).
- **Static-derived/observed only:** `GetUserItemsWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS`, `GetSkillPointsTableWS`, `FetchUserWorthTableWS`, `FetchUserResultMyTableWS`, `FetchUserResultNewsTableWS`, `GetSessionsWS`, `GetWalletDataWS`.
- **Sensitive/state-changing (not exposed as read wrappers):** `GetSocialAccountsWS` (sensitive by heuristic), `UpdateProfileWS`/`TerminateSessionWS` and other mutation endpoints.
- **Runtime payload fixture proof in repo:** none for target profile inventory/equipment/custom-talent endpoints (M15/M17 blocker remains).

## Metadata provenance / build-locale constraints
- Catalog provenance is bundled local static assets (`en-1064.js` / `index-1064.js`), build `1064`, locale `en`; no live fetch.
- Resolver/decoder results are static-observed unless independently runtime-verified by user-supplied redacted fixtures (not present). No fake names; unresolved/unknown/ambiguous/unsupported are explicit.
- `integrate_profile_data(..., resolve_metadata=True)` passes explicit `build`/`locale` to metadata resolution; source provenance labels (`source_build/source_locale/source_captured_at`) are recorded only when caller provides them.

## Integration conflict semantics
- `present` = observed non-null value; `missing` = path absent; `null` = present but null; `unknown` = present but semantics/schema unverified (opaque structures kept as candidates/raw); `unresolved` = reference could not be safely resolved; `conflict` = differing candidates (including null-vs-value) with no canonical selection.
- Raw source snapshots and candidate provenance are preserved; no mutation, no guessing, no auto-merge of unproven equivalent structures.

## M21 changes (minimal, evidence-backed)
- `src/minesweeper_sdk/profile_integration.py`: added module `__all__`; clarified docstring around `build/locale` vs source provenance labels; added raw-payload safety note on source snapshot fields. No semantic change to integration/conflict behavior.
- `examples/profile/metadata_resolution_quickstart.py` (new): local static-observed metadata/codec example (no credentials/network).
- `examples/profile/profile_integration_quickstart.py` (new): pure-data integration example showing conflict + unresolved provenance (no credentials/network).
- `examples/README.md`: indexed new profile/metadata examples.
- No public API renames/removals; no raw-field removal; no schema/metadata fabrication.

## Tests / static checks / packaging
- `PYTHONPATH=src python -m pytest -q tests/unit/test_m20_profile_data_integration.py tests/unit/test_m18_inventory_equipment_metadata.py tests/unit/test_m13_profile_metadata.py tests/unit/test_m14_inventory_equipment_schema.py` => **40 passed**.
- `PYTHONPATH=src python -m pytest -q` => **277 passed, 1 skipped**.
- `PYTHONPATH=src python -m compileall -q src/minesweeper_sdk` => pass.
- `python -m ruff --version` => unavailable in environment (`No module named ruff`).
- `python -m mypy --version` => `mypy 2.4.1 (compiled: no)` available, but full mypy run not claimed here due known Termux/local incompatibility risk seen in earlier milestones; no mypy pass/fail claim.
- Packaging/build (temp outdir): `python -m build --sdist --wheel --outdir /data/data/com.termux/files/home/.cache/opencode/tmp/msw-sdk-build` => built `minesweeper_sdk-0.10.0.tar.gz` and `minesweeper_sdk-0.10.0-py3-none-any.whl`.
- Artifact content check: wheel/sdist both contain `minesweeper_sdk/profile_integration.py` and `minesweeper_sdk/data/profile_metadata_catalog.en-1064.json` (+ `data/__init__.py`).
- Built-wheel smoke import: `import minesweeper_sdk` from wheel succeeded; `integrate_profile_data` and `load_profile_metadata_catalog().provenance.build == "1064"` confirmed.
- Example smoke runs (`PYTHONPATH=src python ...`): `examples/profile/metadata_resolution_quickstart.py` and `examples/profile/profile_integration_quickstart.py` ran locally with expected unresolved/conflict/static-observed output.

## Known limitations / unresolved issues
- No stored redacted runtime payload fixtures for profile inventory/equipment/custom-talent endpoints; nested schemas/ID semantics remain unverified.
- Static metadata/decoder are build-1064/en observed only; not runtime-verified and not locale/build-complete.
- `integrate_profile_data` preserves source snapshots (may include raw payloads supplied by caller); callers must apply their own redaction before persisting/sharing.
- Package install in isolated venv was not executed (network/build-isolation constraints not assumed); wheel/sdist contents + wheel import smoke were verified instead.
- `ruff` unavailable; `mypy` not fully validated in this Termux environment.

## Post-roadmap directions (outside M21)
- Add user-supplied redacted runtime fixtures and promote only fixture-backed field contracts/resolver mappings.
- Extend schema inventory + integration normalizers only where endpoint/build semantics are runtime-proven.
- Add CI/non-Termux static checks (ruff/mypy) and install-from-wheel smoke in clean venv.
- Consider explicit per-snapshot timestamp/provenance fields in source models when evidence-backed.

## Git / commit status
- M21 files intended for commit: `src/minesweeper_sdk/profile_integration.py`, `examples/README.md`, `examples/profile/metadata_resolution_quickstart.py`, `examples/profile/profile_integration_quickstart.py`, `docs/dev/HANDOFF_PROFILE_API_STABILIZATION.md`.
- Preserved unrelated dirty file (not staged): `examples/auth/authenticated_quickstart.py`.
