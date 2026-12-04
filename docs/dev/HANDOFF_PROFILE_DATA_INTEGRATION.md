# Handoff: Profile Data Integration & Consistency (M20)

## Verified repository state (pre-commit)
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Git root: same
- Branch: `main`
- HEAD before M20 commit: `6e98f65` (`feat(m19): complete profile API coverage`)
- Dirty before M20 (preserved, not staged): `M examples/auth/authenticated_quickstart.py`
- No push. No login/2FA. No session/credential read/write. No authenticated RPC. No account-data capture. No network side effects.

## Scope
Implemented a pure-data, local-only profile integration layer that combines already-fetched profile snapshot objects (M12-M19 models/wrappers) without calling endpoints and without mutating source objects.

Inputs supported (all optional): `PlayerProfile` (GetUserDetailDataWS), `UserProfileSummary` (GetUserInfoWS), `UserItemsInventory` (GetUserItemsWS), `EquipmentSnapshot` (GetEquipmentDataWS), `TalentsSnapshot` (GetTalentsDataWS), `CustomTalentsSnapshot` (GetCustomTalentsDataWS), `CustomTalentDetail` (GetCustomTalentDetailDataWS), `MercySystemSnapshot` (GetMercySystemWS), `TalentPointsTableSnapshot` (GetTalentPointsTableWS), `SkillPointsTable` (GetSkillPointsTableWS), `EquipmentQualityInfo` (GetEqQualityWS), worth/result `TablePage` snapshots (`FetchUserWorthTableWS` / `FetchUserResultMyTableWS` / `FetchUserResultNewsTableWS`).

## Architecture / implementation

### New module
- `src/minesweeper_sdk/profile_integration.py`
  - `integrate_profile_data(...) -> IntegratedProfile` pure function (no network/RPC/auth).
  - Dataclasses/models: `IntegratedProfile`, `IntegratedField`, `ProfileSourceRef`, `ProfileFieldProvenance`, `ProfileConflict`, `IntegratedInventoryItem`, `IntegratedEquipmentSlot`, `ProfileValueState`.
  - Evidence labels for provenance only: `EVIDENCE_RUNTIME_RESPONSE_VERIFIED`, `EVIDENCE_STATIC_DERIVED`, `EVIDENCE_STATIC_OBSERVED`, `EVIDENCE_UNKNOWN`.

### Integration behavior
- **Provenance preserved per source/field candidate:** endpoint name, evidence class label, optional caller-provided `source_build`/`source_locale`/`source_captured_at`, source note, path, presence.
- **States are explicit:** `present`, `missing`, `null`, `unknown`, `unresolved`, `conflict`.
- **No canonical guessing:** when scalar candidates differ (or null-vs-value), field state is `conflict`, `value` is `None`, and all candidates/conflicts are retained.
- **Partial profiles supported:** missing sources are simply absent; no fabricated defaults.
- **Opaque/unverified structures preserved:** nested/raw structures (stats maps, talent structures, custom talent payloads, eq quality semantics, table rows, etc.) are kept as source snapshots and represented as unknown-state field candidates with provenance notes; raw payloads are not replaced.
- **Raw IDs preserved:** inventory/equipment references retain `raw_id`/`raw_item` and source path. Metadata resolution is additive only.
- **Metadata resolution (optional):** when `resolve_metadata=True`, uses existing local M18 static-observed resolver/catalog (`resolve_inventory_metadata` / equipment codec) with explicit build/locale guards. Unsupported build/locale, unknown IDs, ambiguous mappings, and unresolved names remain explicit. Generic inventory-map equipment-like numeric IDs are treated as ambiguous (not auto-named) unless context is equipment-specific.
- **No mutation:** source objects are not modified; integration returns new objects.
- **Deterministic:** same inputs produce same `to_dict()` output.

## Provenance rules
- Source provenance is attached only from explicit inputs/known endpoint mapping; no timestamps/build/locale are invented.
- Endpoint evidence labels reflect existing repo evidence posture (runtime-response-verified top-level for some endpoints; static-derived/observed for others). Labels are provenance metadata, not a claim that M20 runtime-verified payload semantics.
- Metadata evidence remains `observed`/`static_observed` as provided by catalog/decoder; never promoted to runtime-verified.
- Conflicts keep both/all candidates with source+path+state+presence; no winner is selected.

## Audit findings (design-relevant)
- **Overlapping identity fields:** `id/username/country` appear in `PlayerProfile` and `UserProfileSummary`; integrated as scalar candidates with conflict detection.
- **Overlapping/ambiguous structures:** `customTalentData` appears in detail/items/custom-talents contexts; tokens/equipment-related maps appear across `UserItemsInventory` and `EquipmentSnapshot` with unverified internal schemas. M20 keeps these as separate opaque/source-preserving fields/entries (no semantic merge).
- **Equipment/item semantics unverified:** `GetUserItemsWS`/`GetEquipmentDataWS` nested structures and ID semantics are not fully runtime-verified; generic numeric IDs in item maps may be ambiguous. M20 preserves raw IDs and only adds metadata where resolver evidence/build/locale allows.
- **No runtime fixture proof in repo:** M15/M16/M17 blockers remain; integration does not claim runtime schema verification.

## Files changed (M20)
- `src/minesweeper_sdk/profile_integration.py` (new)
- `src/minesweeper_sdk/__init__.py` (exports)
- `docs/API_REFERENCE.md` (M20 API section)
- `docs/QUICKSTART.md` (M20 pure-data example)
- `tests/unit/test_m20_profile_data_integration.py` (new)
- `docs/dev/HANDOFF_PROFILE_DATA_INTEGRATION.md` (this file)

## Validation
- `PYTHONPATH=src python -m pytest -q tests/unit/test_m20_profile_data_integration.py` => **12 passed**
- `PYTHONPATH=src python -m pytest -q tests/unit/test_m12_profile_api.py tests/unit/test_m13_profile_metadata.py tests/unit/test_m14_inventory_equipment_schema.py tests/unit/test_m15_runtime_profile_evidence.py tests/unit/test_m18_inventory_equipment_metadata.py tests/unit/test_m19_profile_api_coverage.py tests/unit/test_m20_profile_data_integration.py` => **57 passed**
- `PYTHONPATH=src python -m pytest -q` => **277 passed, 1 skipped**
- `PYTHONPATH=src python -m compileall -q src/minesweeper_sdk` => pass
- `python -m ruff --version` => unavailable (`No module named ruff`)
- `mypy` not rerun (known Termux/local mypy binary incompatibility in this environment; no mypy pass/fail claim)

## Unresolved issues / limits
- No stored redacted runtime payload fixtures for profile inventory/equipment/custom-talent endpoints; nested field semantics remain unverified.
- Integration cannot know endpoint call timestamps unless caller passes `source_captured_at`; per-snapshot timestamps are not modeled in existing snapshot classes.
- `customTalentData`/tokens/boost maps may represent overlapping concepts across endpoints, but equivalence is not proven; M20 does not auto-merge them.
- Generic item-map numeric IDs in ambiguous equipment-like ranges are intentionally not auto-named without equipment-specific context.
- Equipment slot/item structure extraction is conservative/best-effort; unknown nested shapes are preserved as unknown/unresolved.

## Safe next step (M21 suggestion)
- Add fixture-backed schema contracts for M12/M19 profile endpoints using existing M16/M17 pipeline when user supplies redacted runtime fixtures; then extend integration with evidence-backed field normalizers only where runtime semantics are proven (including per-endpoint timestamp/provenance metadata if fixtures provide it). No auth capture automation.
