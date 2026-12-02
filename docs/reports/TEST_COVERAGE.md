# Test Coverage Report (`minesweeper-sdk 0.1.1`)

Executed via `python3 -m pytest -v --cov=minesweeper_sdk --cov-report=term-missing tests/` on Python `3.14.10` (`pytest 9.2.0`, `pytest-cov 7.1.0`):

- **Total Tests**: **17 passed** (verified across repeated runs: `3.06s` with coverage, `2.15s` without)
- **Total Line Coverage**: **87%** (`1,100` statements, `143` missed)

## Test Suites

1. [tests/test_protocol_inspector.py](../../tests/protocol/test_protocol_inspector.py) (3 tests) — Offline correlation, unmapped event/schema-diff detection, deterministic output.
2. [tests/test_sdk_codecs_and_schemas.py](../../tests/unit/test_sdk_codecs_and_schemas.py) (6 tests) — Engine.IO/Socket.IO codecs, `AuthConfig` & `SessionState` redaction, registry & schema validation, ID wrap, offline CLI.
3. [tests/test_sdk_client_and_server.py](../../tests/integration/test_sdk_client_and_server.py) (2 tests) — Local mock server lifecycle, `ApiEvent`/`ContactsEvent`/`SkipEvent`/unknown event dispatch, timeout, `server_error`, reconnect.
4. [tests/test_sdk_hardening.py](../../tests/integration/test_sdk_hardening.py) (6 tests) — Concurrent out-of-order RPC correlation, serialized rate limiter, cancellation & disconnect cleanup, Engine.IO heartbeat timeout reconnect, `SESSION_CLOSED` reconnect termination, ID collision prevention, 6-tier `SafetyClass` gating, payload size limits.
5. **Isolated Wheel Verification**: Installed `dist/minesweeper_sdk-0.1.1-py3-none-any.whl` into a clean venv outside the repository and verified `MinesweeperClient().capabilities` and `minesweeper-sdk inspect`.
