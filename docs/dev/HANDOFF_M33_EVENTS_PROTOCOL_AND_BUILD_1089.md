# Handoff - Events Completion, Protocol Hardening & Build 1089 Sync (M33)

## Scope & Branch

- **Milestone**: M33 (Phase 3 of 4: Inventory -> Read-Only + Runtime Evidence -> Events & Protocol -> Write API Review)
- **Branch**: `feat/m33-events-protocol-and-build-1089` (branched from `feat/m32-readonly-expansion-and-evidence` @ `dfd672d`)
- **Synced protocol baseline**: build `1089` (`254` WS controllers, `47` typed events, `9` protocol events, `4` synthetic SDK events)
- **Pre-existing dirty/untracked files**: preserved untouched (`docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`, `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `output.txt`).

## 1. Summary of Parallel Implementation (4 Disjoint `Gemini Helium (High)` Subagents)

1. **Events System & Lifecycle Fixes (`EV-1`, `EV-2`, `EV-3`)**:
   - Fixed `EVENT_DOMAIN_MAP` typo (`LoadMoreEvent` removed; `ChatLoadMoreEvent` retained; `server_selection_*` mapped to `"servers"`), registered `SYNTHETIC_SDK_EVENTS` separately in [registry.py](../../src/minesweeper_sdk/events/registry.py) (preserving `len(registry)==56`, `list_typed()==47`, `list_protocol()==9`, `list_synthetic()==4`).
   - Added frozen typed `PushEvent` subclasses for all `47` typed + `9` protocol + `4` synthetic events in [models.py](../../src/minesweeper_sdk/events/models.py) and exported them in [__init__.py](../../src/minesweeper_sdk/events/__init__.py).
   - Fixed [connection.py](../../src/minesweeper_sdk/roles/connection.py) to dispatch `connect`, `connect_error`, and `disconnect` lifecycle events (with safe nested `data` dict checks).
   - Tests: [test_m33_events_and_lifecycle.py](../../tests/unit/test_m33_events_and_lifecycle.py).
2. **Protocol Schema Enrichment & Validator Hardening**:
   - Created [enrich_protocol_schemas.py](../../scripts/enrich_protocol_schemas.py): enriched all `47` typed events in [EVENT_CATALOG.json](../../protocol/EVENT_CATALOG.json) with static-derived `payload_schema` and all `15` `Fetch*TableWS.json` controllers with `table_query_wrapper_fields` and `table_params_fields`, mirrored byte-for-byte under `src/minesweeper_sdk/_protocol_data/protocol/`.
   - Hardened `SchemaValidator.validate_request(..., strict=False)` in [validator.py](../../src/minesweeper_sdk/schemas/validator.py) for `table_query_object` validation and optional `strict=True` required-key enforcement on complete `object` schemas.
   - Tests: [test_m33_protocol_and_validator.py](../../tests/unit/test_m33_protocol_and_validator.py).
3. **Build 1089 Catalog Sync & New Read-Only Wrappers**:
   - Created idempotent [sync_build_1089_catalog.py](../../scripts/sync_build_1089_catalog.py) adding `AdminGetSameIpsWS`, `GetAllTalentsWS`, `GetGuessesWS`, and `GetWinChanceWS` (`250 -> 254`, mirrored under `_protocol_data/`).
   - Bumped `CLIENT_BUILD_VERSION = 1089` in [config.py](../../src/minesweeper_sdk/config.py).
   - Added `equipment.get_all_talents()`, `gameplay.get_guesses()`, and `gameplay.get_win_chance()`.
   - Tests: [test_m33_build_1089_apis.py](../../tests/unit/test_m33_build_1089_apis.py).
4. **Live Probe Schema Debugging**:
   - Fixed [verify_readonly_live.py](../../scripts/verify_readonly_live.py) root causes found in `assets/index-1064.js`: exact `g174()` params and routes (`/economy`, `/my-games`, `/chat-history`), `GetNewTradeDataWS(category=1)`, `GetRatesGraphDataWS(item="M", currency="USD")`, `GetWorthGraphDataWS(currency="USD")`, `GetRecapWS(year=2024)`, `allChamps` `season`/`myStat` sample ID extraction, and optional build-1089 probes (`GetAllTalentsWS`, `GetGuessesWS`, `GetWinChanceWS`).
   - Tests: [test_m32_verify_readonly_live.py](../../tests/unit/test_m32_verify_readonly_live.py) (`11 passed`).

## 2. Live Read-Only Re-Probe Results (Build 1089, Authenticated Opt-In Session)

- First attempt hit a transient `ConnectionTimeoutError` to `wss://main3.minesweeper.online`; retry succeeded cleanly:
  - `auth_mode=authenticated`, `session_status=active`, `active_client_version=1089`, `node=main3`
  - `total_probed=78`, **`runtime-response-verified=66`** (+19 over M32's 47), `rpc_error=11`, `skipped_no_sample_id=1`
  - Newly verified highlights: **11/15 `Fetch*TableWS`**, **`GetGuessesWS` & `GetWinChanceWS` (on `hint` role, new in build 1089)**, `GetTradeDetailDataWS(visit=False)`, `GetArenaDetailDataWS`, `GetGameSeriesWS`, `GetHauntedBoardsWS`, `GetNewTradeDataWS`, `GetRatesGraphDataWS`.
  - Artifact: [readonly_verification_redacted.json](../../evidence/LIVE_VERIFIED/readonly_verification_redacted.json) (0 secret matches in `validate_repo.py` and `validate_runtime.py`).

## 3. Cumulative Coverage Progression (M31 -> M32 -> M33)

| Metric | M31 | M32 | M33 |
| :--- | ---: | ---: | ---: |
| `total_controllers` | 250 | 250 | **254** |
| `sdk_implemented` | 68 | 91 | **94** |
| `runtime_response_verified` (`LIVE_VERIFIED`) | 40 | 60 | **73** |
| `capture_available` (redacted) | 10 | 50 | **69** |
| `live_verified_without_capture` | 30 | 10 | **4** |
| `mock_verified` | 77 | 104 | **108** |
| `IMPLEMENTED` (static-only wrapped) | 28 | 31 | **21** |
| `SCHEMA_KNOWN` | 41 | 18 | **18** |
| `BLOCKED` | 125 | 125 | **126** |
| `UNSUPPORTED` | 16 | 16 | **16** |

See [EVIDENCE_REGISTRY.json](../../evidence/EVIDENCE_REGISTRY.json), [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md), and [API_INVENTORY_AUDIT.json](../../discovery/API_INVENTORY_AUDIT.json).

## Downstream Note for `msw-market-agent`

- `msw-market-agent/.github/workflows/ci.yml` is currently pinned to `497c775` (`250` controllers), so it remains completely unaffected. When bumping `SDK_REF` after merging M31–M33, update `msw-market-agent`'s `audit-sdk` controller-count assertion from `250` to `254`.

## Next Milestone

- **Phase 4 (M34)**: Comprehensive Write API Reassessment & Safety Policy v2 (audit all `162` non-read controllers: `74 StateChanging`, `21 Sensitive`, `48 Administrative`, `16 Unknown`, plus `3` `side_effect_caution` read-ish controllers — trading risk analysis, idempotency/no-retry-on-timeout design, opt-in gate architecture, and permanent exclusion list).
