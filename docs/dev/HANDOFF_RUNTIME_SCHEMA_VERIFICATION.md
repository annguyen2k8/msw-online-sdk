# Handoff: Runtime Schema Verification (M17)

## Scope / constraints
- Repository: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD before M17: `cccd4d8` (`feat(m16): add profile runtime evidence pipeline`)
- M16 handoff read: `docs/dev/HANDOFF_PROFILE_RUNTIME_PIPELINE.md`
- No login/OTP, no authenticated RPC, no session/credential reads, no network capture, no auto-collection of runtime data.
- Only existing repo evidence + user-supplied fixture pipeline/tests were used.
- No synthetic/template fixture was promoted to runtime-verified.
- Unrelated dirty file preserved (not staged/committed): `examples/auth/authenticated_quickstart.py`.

## 1) Evidence audit (M16 pipeline + repo evidence)

### Evidence classes used
- **Runtime fixture payloads (redacted, user-supplied):** **NONE present in repo** for target profile endpoints.
- **Static-observed protocol/controller metadata:** local `protocol/controllers/*.json` (build 1064 evidence labels / runtime_verification metadata). This is protocol metadata evidence, not a stored runtime response payload fixture.
- **Selective live verification capture metadata:** `evidence/LIVE_VERIFIED/selective_verification_redacted.json` contains only status/payload_type for `GetAllEventsWS`, `GetGuidesWS`, `GetHofTableWS`, `GetHelpPageWS`, `GetTalentsDataWS`, `GetArenaDataWS`, `GetQuestsWS` (no payload bodies, no target endpoint runtime payload fixtures). `GetTalentsDataWS` appears as `runtime-response-verified` with `payload_type=dict` only.
- **Raw live capture:** `evidence/LIVE_VERIFIED/raw_capture_redacted.json` contains frame captures but no `GetUserItemsWS`/`GetEquipmentDataWS`/`GetCustomTalentsDataWS`/`GetCustomTalentDetailDataWS`/`GetEqQualityWS` payload fixtures.
- **Synthetic/template fixtures:** used only in unit tests; explicitly marked `synthetic`/`template` and never treated as runtime evidence.

### Audit conclusion
No target endpoint has a stored redacted runtime payload fixture in-repo that can support full field-level runtime schema verification. M17 therefore implements verifiable local schema-contract/drift tooling and protocol-metadata inventory, with explicit blockers for runtime fixture verification.

## 2) M17 implementation (verifiable, local-only)

### Code
- `src/minesweeper_sdk/evidence_pipeline/schema_verification.py` (new):
  - `observe_payload_schema(...)` builds evidence-bound schema contracts from payloads (top-level/nested fields, observed types, null-vs-present distinction, dynamic-key map detection via `*` wildcard paths, array item sampling, depth/node limits).
  - `build_schema_contract_from_fixture(...)` preserves fixture provenance/classification/verification status; never promotes runtime verification.
  - `build_contract_from_protocol_controller(...)` / `build_profile_schema_inventory(...)` build conservative contracts from local protocol controller JSON metadata (no network). Marks missing runtime payload fixture as unresolved.
  - `compare_schema_contracts(...)` compares two contracts and reports `added`, `removed`, `type_changed`, `nullability_changed`, `structure_changed`, `presence_changed` with confidence/ambiguity notes. Same-build/incomplete/non-runtime-verified comparisons are downgraded to low confidence to avoid false-positive drift claims. No SDK model auto-fix.
  - JSON-serializable `to_dict()` contracts/reports + save/load helpers.
- `src/minesweeper_sdk/evidence_pipeline/importer.py`:
  - extended supported endpoint scope for M17 profile-related read endpoints: `GetEqQualityWS`, `GetTalentsDataWS`, `GetMercySystemWS`, `GetTalentPointsTableWS`, `GetSkillPointsTableWS` (existing M16 endpoints retained).
  - added conservative shape checks for new endpoints / known fields.
- `src/minesweeper_sdk/evidence_pipeline/comparison.py`: updated endpoint context note for M17 scope.
- `src/minesweeper_sdk/evidence_pipeline/__init__.py` and `src/minesweeper_sdk/__init__.py`: exported M17 schema verification API/types.

### Tests
- `tests/unit/test_m17_runtime_schema_verification.py` (new): covers runtime-candidate contract provenance, static-only protocol contract (not runtime verified), synthetic fixture rejection as runtime evidence, missing provenance incomplete, nested structures, dynamic keys, null-vs-missing/presence, additions/removals/type changes/nullability/structure drift, incomplete-fixture false-positive drift prevention, same-build ambiguity, protocol inventory blocker status, and guardrail that existing live capture files contain no target runtime payload fixtures.

## 3) Schema verification status by endpoint

| Endpoint | Existing evidence (repo) | M17 contract/drift tooling support | Runtime schema verified? | Blocker / what is needed |
|---|---|---|---|---|
| `GetUserItemsWS` | Protocol schema static-only (`request_schema` userId; no response field map). No runtime fixture payload. | Yes (import/validate/redact/contract/drift when fixture supplied). | **No** | Need user-supplied redacted runtime payload fixture(s) with provenance/build; confirm top-level + nested `items`/`eq`/`tokensUsed`/`ct`/`customTalentData` types, dynamic keys, null/missing semantics across builds. |
| `GetEquipmentDataWS` | Protocol metadata marks runtime-response-verified for top-level fields (`userStat`, `availableEqItems`, `slots`, `refreshment`, `actualBoosts`, `bonuses`, `eliteAdded`) but **no stored redacted runtime payload fixture** in repo. | Yes. | **Partial (metadata only), not runtime-fixture-verified** | Need redacted runtime payload fixture(s) to verify nested field types/shapes (slot objects, availableEqItems map value types, actualBoosts value types, refreshment fields), nullability, optional fields, and cross-build drift. |
| `GetCustomTalentsDataWS` | Protocol schema static-only; no response field map; no runtime fixture payload. | Yes. | **No** | Need redacted runtime payload fixture(s) with provenance/build; confirm `userItems/userCt/customTalentData/sales/user/estPrice/maxSlots` presence/types and nested structures. |
| `GetCustomTalentDetailDataWS` | Protocol schema static-only; no response field map; no runtime fixture payload. | Yes. | **No** | Need redacted runtime payload fixture(s); confirm `talent/logs/userData/trade/estPrice/inUse` presence/types and nested structures. |
| `GetEqQualityWS` | Protocol schema static-only; no response field map; no runtime fixture payload. | Yes. | **No** | Need redacted runtime payload fixture(s); confirm `eqQuality` structure, key/value types, dynamic keys, nullability. |
| `GetTalentsDataWS` | Selective live verification metadata says runtime-response-verified (`payload_type=dict`) but no payload body/fields captured; no redacted runtime fixture payload. | Yes. | **Top-level type only (metadata), not field-verified** | Need redacted runtime payload fixture with field-level body to verify top-level/nested fields, dynamic keys, nullability, and build provenance. |
| `GetMercySystemWS` | Protocol metadata runtime-response-verified with `mercySystem` field; no stored runtime fixture payload. | Yes. | **Partial (metadata only), not runtime-fixture-verified** | Need redacted runtime payload fixture(s) to verify `mercySystem` concrete type/structure and nullability. |
| `GetTalentPointsTableWS` | Protocol metadata runtime-response-verified with `expToTp` field; no stored runtime fixture payload. | Yes. | **Partial (metadata only), not runtime-fixture-verified** | Need redacted runtime payload fixture(s) to verify `expToTp` structure/key/value types. |
| `GetSkillPointsTableWS` | Protocol schema static-only; no runtime fixture payload. | Yes. | **No** | Need redacted runtime payload fixture(s) for `type`/`result` concrete structure (mastery/ws variants) and nullability. |
| `GetUserDetailDataWS` (related, M12/M16 context) | Protocol metadata runtime-response-verified with field map; no stored redacted runtime payload fixture body in repo. | Yes (already in M16 scope). | **Partial (metadata only), not runtime-fixture-verified** | Need redacted runtime payload fixture(s) to verify nested `user`/stats/maps shapes and unknown-field drift across builds. |

## 4) Schema drift mechanism

Implemented (`compare_schema_contracts`):
- Detects: field additions/removals, observed type changes, nullability/presence changes (null vs missing), nested structure kind changes.
- Build-aware metadata in report (`old_build`/`new_build`) and ambiguity warning when same build.
- False-positive protection: non-runtime-verified/template/synthetic/incomplete evidence => low confidence + ambiguity notes; removal/addition notes explicitly say missing may be fixture incompleteness.
- No auto SDK model updates.

## 5) Validation

Commands run (main repo, `PYTHONPATH=src`):

| Command | Result |
|---|---|
| `python -m pytest -q tests/unit/test_m17_runtime_schema_verification.py tests/unit/test_runtime_profile_evidence_pipeline.py tests/unit/test_m14_inventory_equipment_schema.py tests/unit/test_m15_runtime_profile_evidence.py` | **37 passed** |
| `python -m pytest -q` | **247 passed, 1 skipped** |
| `python -m compileall -q src/minesweeper_sdk` | passed |
| `python -m ruff check ...` | unavailable (`No module named ruff`) |
| `mypy` | not runnable in this Termux environment (known local mypy/ast_serialize breakage) |

## 6) Files changed (M17)

- `src/minesweeper_sdk/evidence_pipeline/schema_verification.py` (new)
- `src/minesweeper_sdk/evidence_pipeline/importer.py`
- `src/minesweeper_sdk/evidence_pipeline/comparison.py`
- `src/minesweeper_sdk/evidence_pipeline/__init__.py`
- `src/minesweeper_sdk/__init__.py`
- `tests/unit/test_m17_runtime_schema_verification.py` (new)
- `docs/API_REFERENCE.md`
- `docs/QUICKSTART.md`
- `evidence/RUNTIME_PROFILE_EVIDENCE_GUIDE.md`
- `docs/dev/HANDOFF_RUNTIME_SCHEMA_VERIFICATION.md` (this file)

## 7) Remaining blockers (explicit)

1. **No stored redacted runtime payload fixtures** for `GetUserItemsWS`, `GetEquipmentDataWS`, `GetCustomTalentsDataWS`, `GetCustomTalentDetailDataWS`, `GetEqQualityWS` (and no field-level payload body for `GetTalentsDataWS` despite metadata-only live verification). This blocks true runtime schema verification.
2. Existing live capture metadata proves some endpoint responses occurred historically but does not provide reusable redacted field-level payload fixtures in repo.
3. Runtime semantics for dynamic ID-keyed maps (`items`, `eq`, `availableEqItems`, `tokensUsed`, `eqQuality`, custom talent maps) remain unverified until real fixtures are supplied.
4. Build drift cannot be confirmed without >=2 real runtime fixtures from different builds for the same endpoint.

## 8) Safe next step

When user provides redacted runtime fixtures (using M16/M17 pipeline), import+redact locally, generate schema contracts per fixture, compare by endpoint/build, then promote only fields backed by those fixtures to "runtime fixture verified" in docs/tests. Do not guess missing data.
