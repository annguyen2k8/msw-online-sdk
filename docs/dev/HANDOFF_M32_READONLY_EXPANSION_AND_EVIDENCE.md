# Handoff - Read-Only API Expansion, Edge-Case Fixes & Live Evidence (M32)

## Scope & Branch

- **Milestone**: M32 (Phase 2 of 4: Inventory -> Read-Only + Runtime Evidence -> Events & Protocol -> Write API Review)
- **Branch**: `feat/m32-readonly-expansion-and-evidence` (branched from `feat/m31-api-inventory-and-audit` @ `ba90908`)
- **Canonical protocol baseline**: build `1064` (`250` controllers); live verification refreshed `active_client_version=1089` at runtime without altering canonical controller count (`250`).
- **Pre-existing dirty/untracked files**: preserved untouched (`docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`, `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `output.txt`).

## 1. Summary of Parallel Implementation (4 Disjoint `Gemini Helium (High)` Subagents)

1. **Core Edge-Case Fixes & Market/Account Wave 2A/2B**:
   - Excluded `bool` from numeric checks in [session.py](../../src/minesweeper_sdk/auth/session.py), [post_2fa.py](../../src/minesweeper_sdk/auth/post_2fa.py), [server_selection.py](../../src/minesweeper_sdk/server_selection.py), and [account.py](../../src/minesweeper_sdk/domains/account.py).
   - Fixed JSON `null` coercion for `itemType`/`coinClass` in [marketplace.py](../../src/minesweeper_sdk/domains/marketplace.py).
   - Added 9 read-only wrappers: `get_emc_data`, `get_nft(is_update=False)`, `get_recap`, `get_best_offer_trade`, `get_new_trade_data`, `get_new_exchange_data`, `get_rates_graph_data`, `get_worth_graph_data`, `fetch_nft_table`.
   - Unit tests: [test_m32_edge_cases_and_market_wave.py](../../tests/unit/test_m32_edge_cases_and_market_wave.py) (`20 passed`).
2. **Read-Only Domains Wave 2B/2C**:
   - Excluded `bool` from `count` and `maintenance_time` in [leaderboards.py](../../src/minesweeper_sdk/domains/leaderboards.py).
   - Added 14 read-only wrappers across `equipment`, `leaderboards`, `championship`, `quests`, `events`, `gameplay`, and `chat`: `get_burn_data`, `get_initiation_data`, `fetch_level_stat_table`, `fetch_chat_message_table`, `get_game_series`, `fetch_champ_best_results`, `get_champ_lobbies`, `get_haunted_boards`, `check_champ_reward_issued`, `get_global_quest_positions`, `get_send_friend_quest_data`, `get_wheel_data`, `request_watchers` (fire-and-forget), `load_more_messages` (fire-and-forget).
   - Intentionally kept the 3 `side_effect_caution` controllers (`CheckArenaFinishedWS`, `CheckEventCompensationWS`, `CheckPvpSeasonRewardWS`) unwrapped.
   - Unit tests: [test_m32_domains_wave_2bc.py](../../tests/unit/test_m32_domains_wave_2bc.py) (`40 passed`).
3. **Evidence Pipeline Expansion**:
   - Expanded `SUPPORTED_ENDPOINTS` in [importer.py](../../src/minesweeper_sdk/evidence_pipeline/importer.py) to all `92` safe read-only controllers while preserving `PROFILE_SUPPORTED_ENDPOINTS` (`10`).
   - Added `build_readonly_schema_inventory()` in [schema_verification.py](../../src/minesweeper_sdk/evidence_pipeline/schema_verification.py) and exported both from [__init__.py](../../src/minesweeper_sdk/evidence_pipeline/__init__.py).
   - Unit tests: [test_m32_evidence_pipeline_expansion.py](../../tests/unit/test_m32_evidence_pipeline_expansion.py).
4. **Live Read-Only Verification Tooling**:
   - Added [verify_readonly_live.py](../../scripts/verify_readonly_live.py) with hard-coded `BLOCKED_CONTROLLERS`, `SafetyClass` enforcement, explicit `refresh_client_version()` after `from_session_file()`, safe defaults (`isUpdate=False`, `tradeDetailVisit=False`), strict redaction matching both `validate_repo.py` and `validate_runtime.py`, deterministic payload compaction, and dual mirroring to `src/minesweeper_sdk/_protocol_data/protocol/controllers/`.
   - Unit tests: [test_m32_verify_readonly_live.py](../../tests/unit/test_m32_verify_readonly_live.py) (`8 passed`).

## 2. Opt-In Live Read-Only Verification Results

Executed:

```bash
PYTHONPATH=src python3 scripts/verify_readonly_live.py --session-file ~/.config/minesweeper-sdk/session.json --update-protocol
```

- **Auth mode**: `authenticated` (`session_status=active`, local session file untouched and never printed)
- **Live build version**: `1089` (auto-refreshed before connecting `main3`)
- **Artifact**: [readonly_verification_redacted.json](../../evidence/LIVE_VERIFIED/readonly_verification_redacted.json) (passed `validate_repo.py` and `validate_runtime.py` secret scans with 0 matches)
- **Probe summary**: `total_probed=69`, `runtime-response-verified=47`, `rpc_error=17`, `skipped_no_sample_id=5`
- **Notable observations for Phase 3**:
  - 10 `Fetch*TableWS` probes returned `ServerRPCError: Server error: ''` due to `de` table query subclass parameters requiring deeper static extraction in Phase 3.
  - `GetNftWS`, `GetNewExchangeDataWS`, and `GetCustomTalentsDataWS` returned `NotFoundEvent` for the probed sample IDs (confirming the RPC route is live while lacking matching data for those IDs).
  - `GetRatesGraphDataWS`, `GetWorthGraphDataWS`, `GetNewTradeDataWS`, and `GetRecapWS` returned `ServerRPCError: Server error: ''` (likely parameter-shape adjustments needed after inspecting `index-1064.js`/`index-1089.js` callers in Phase 3).

## 3. Updated Registry & Coverage Metrics

Synced via [build_evidence_registry.py](../../scripts/build_evidence_registry.py), [validate_protocol.py](../../scripts/validate_protocol.py), [validate_runtime.py](../../scripts/validate_runtime.py), and [audit_api_inventory.py](../../scripts/audit_api_inventory.py):

| Metric | M31 (Before) | M32 (After) | Delta |
| :--- | ---: | ---: | ---: |
| `total_controllers` | 250 | 250 | 0 |
| `sdk_implemented` | 68 | 91 | +23 |
| `runtime_response_verified` (`LIVE_VERIFIED`) | 40 | 60 | +20 |
| `capture_available` | 10 | 50 | +40 |
| `live_verified_without_capture` | 30 | 10 | -20 |
| `mock_verified` | 77 | 104 | +27 |
| `unwrapped_safe_count` | 26 | 3 | -23 |
| `IMPLEMENTED` (static-only wrapped) | 28 | 31 | +3 |
| `SCHEMA_KNOWN` | 41 | 18 | -23 |

See [EVIDENCE_REGISTRY.json](../../evidence/EVIDENCE_REGISTRY.json), [COVERAGE_MATRIX.md](../../discovery/COVERAGE_MATRIX.md), and [API_INVENTORY_AUDIT.json](../../discovery/API_INVENTORY_AUDIT.json).

## Next Milestone

- **Phase 3 (M33)**: Fix the 3 event-pipeline defects (`EV-1..EV-3`), extract payload schemas & typed models for `47` typed events, resolve the `14` `Fetch*TableWS` + `4` graph/trade/recap request shapes, strengthen `SchemaValidator`, and coordinate the build-`1089` catalog refresh (`+4` controllers).
