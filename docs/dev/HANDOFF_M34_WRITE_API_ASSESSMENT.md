# Handoff - Write API Reassessment, Safety Policy v2 & Unknown Reclassification (M34)

## Scope & Branch

- **Milestone**: M34 (Phase 4 of 4 — completes the M31 -> M32 -> M33 -> M34 roadmap)
- **Branch**: `feat/m34-write-api-assessment-and-safety-v2` (branched from `feat/m33-events-protocol-and-build-1089` @ `fd6ad49`)
- **Pre-existing dirty/untracked files**: preserved untouched (`docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`, `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `output.txt`).
- **Write safety**: zero live mutating/write RPC calls were made; zero default mutating domain wrappers exposed.

## 1. Summary of Parallel Implementation (3 Disjoint `Gemini Helium (High)` Subagents)

1. **Safety Policy v2 & Write Guard**:
   - Added [write_policy.py](../../src/minesweeper_sdk/write_policy.py) with `WriteRiskTier` (7 tiers), `WritePolicyConfig`, `WritePolicyDecision`, `classify_write_risk()` (fail-closed), `get_controller_reversibility()`, `is_controller_retry_safe()`, `evaluate_write_policy()`, and `describe_controller_write_profile()`.
   - Integrated `write_policy: WritePolicyConfig | None = None` into [config.py](../../src/minesweeper_sdk/config.py), [dispatcher.py](../../src/minesweeper_sdk/rpc/dispatcher.py) (with `dry_run` pre-send stop, `strict_validation`, sanitized `audit_hook` recording keys only, and 100% backward compatibility when `write_policy=None`), [client.py](../../src/minesweeper_sdk/client.py), and [__init__.py](../../src/minesweeper_sdk/__init__.py).
   - Tests: [test_m34_write_policy.py](../../tests/unit/test_m34_write_policy.py) (`24 passed` with `test_sdk_hardening.py`).
2. **Reclassification of All 16 Former `Unknown` Controllers (`0 Unknown` Remaining)**:
   - Updated [loader.py](../../src/minesweeper_sdk/schemas/loader.py): 12 -> `StateChanging`, 2 -> `PublicReadOnly` (`AnalyseBoardWS`, `SyncLobbyStateWS`), 2 -> `SessionScoped` (`InitBillingWS`, `InitChatWS`).
   - Added 4 read/bootstrap wrappers: `multiplayer.sync_lobby_state()`, `gameplay.analyse_board()`, `shop.get_billing_init_data()`, and `chat.init_chat()` (`expect_response=False`).
   - Tests: [test_m34_unknown_reclassification.py](../../tests/unit/test_m34_unknown_reclassification.py).
3. **Write API Assessment & Architecture Spec**:
   - Added [audit_write_apis.py](../../scripts/audit_write_apis.py), generating [WRITE_API_ASSESSMENT.json](../../discovery/WRITE_API_ASSESSMENT.json) and [WRITE_API_ASSESSMENT.md](../WRITE_API_ASSESSMENT.md).
   - Covers all `155` non-read controllers (`32 high_risk_financial`, `36 gameplay_and_progression`, `19 low_risk_state`, `19 sensitive_account`, `49 permanently_forbidden` = `48 Administrative` + `DeleteAccountWS`), `5` `side_effect_caution_reads`, `2` `caution_flag_reads`, and `7` trading/exchange preconditions aligned with `msw-market-agent`'s `SELL_API_RESEARCH.md`.
   - Tests (including direct `write_policy.classify_write_risk()` parity check across all `155` non-read controllers): [test_m34_write_api_assessment.py](../../tests/unit/test_m34_write_api_assessment.py).

## 2. Safe Read-Only Live Probe of Newly Reclassified Controllers

- Probed `InitBillingWS` (`main`) and `AnalyseBoardWS` (`hint`) via [verify_readonly_live.py](../../scripts/verify_readonly_live.py) (zero write controllers probed):
  - `InitBillingWS`: **`runtime-response-verified`** (`ApiEvent`, keys: `bonuses`, `premiumTo`, `rates`, `ratesYesterday`, `specialOffers`, `userExp`, `userItems`, `userScore`).
  - `AnalyseBoardWS`: `SkipEvent` (live on `hint`, skipped for the completed sample game).
  - Overall run: `total_probed=80`, `runtime-response-verified=66`, `skip_event=1`, `timeout=1`, `rpc_error=11`, `skipped_no_sample_id=1`.
  - Artifact [readonly_verification_redacted.json](../../evidence/LIVE_VERIFIED/readonly_verification_redacted.json) passed `validate_repo.py` and `validate_runtime.py` with 0 secret matches.

## 3. Full 4-Phase Progression (Baseline -> M31 -> M32 -> M33 -> M34)

| Metric | Start (497c775) | M31 (`ba90908`) | M32 (`dfd672d`) | M33 (`fd6ad49`) | M34 (Current) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `total_controllers` | 250 | 250 | 250 | 254 | **254** |
| `CLIENT_BUILD_VERSION` | 1069 | 1069 | 1069 | 1089 | **1089** |
| `sdk_implemented` | 65 (stale) | 68 | 91 | 94 | **98** |
| `runtime_response_verified` (`LIVE_VERIFIED`) | 40 | 40 | 60 | 73 | **74** |
| `capture_available` (redacted) | 10 | 10 | 50 | 69 | **70** |
| `live_verified_without_capture` | 30 | 30 | 10 | 4 | **4** |
| `mock_verified` | 68 | 77 | 104 | 108 | **132** |
| `unknown_safety_count` (`UNSUPPORTED`) | 16 | 16 | 16 | 16 | **0** |
| `safe_read_and_session` | 92 | 92 | 92 | 95 | **99** |
| `typed_events` with `payload_schema` | 0 / 47 | 0 / 47 | 0 / 47 | 47 / 47 | **47 / 47** |
| `Fetch*TableWS` enriched | 0 / 15 | 0 / 15 | 0 / 15 | 15 / 15 | **15 / 15** |

## 4. Recommended Follow-Up Options

1. Merge the stacked branch chain (`chore/sdk-codebase-cleanup` -> `feat/m31` -> `feat/m32` -> `feat/m33` -> `feat/m34`) to `main` and cut a minor release (e.g. `v0.11.0`).
2. Update `msw-market-agent`'s `SDK_REF` and `audit-sdk` expected controller count (`250 -> 254`).
3. Reconcile the 5 pre-existing dirty/untracked M25/quickstart files separately.
4. Keep CLI consolidation (Option 1: fold `info`/`inspect` into `msw-sdk`) as its own small follow-up milestone.
