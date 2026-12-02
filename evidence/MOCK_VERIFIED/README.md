# Mock-Verified Evidence (`MOCK_VERIFIED`)

Mock verification exercises the Python SDK against deterministic local `aiohttp` Engine.IO v4 / Socket.IO v5 test servers and RPC stubs in `tests/`. Mock verification validates client framing, correlation, rate limiting, safety gating, authentication transitions, and domain service contracts without claiming live server confirmation for uncaptured controllers.

## Mock Verification Suites

- **Integration & Mock WebSocket Server Suites (`tests/integration/`)**:
  - [`../../tests/integration/test_sdk_client_and_server.py`](../../tests/integration/test_sdk_client_and_server.py) — Handshake, `ApiEvent`/`ContactsEvent`/`SkipEvent`/unknown events, timeouts, `server_error`, reconnects
  - [`../../tests/integration/test_sdk_hardening.py`](../../tests/integration/test_sdk_hardening.py) — Concurrent out-of-order correlation, rate-limit serialization, heartbeat timeouts, `SafetyClass` gating, payload limits
  - [`../../tests/integration/test_auth_system.py`](../../tests/integration/test_auth_system.py) — Guest bootstrap, login, refresh, logout, expiration
  - [`../../tests/integration/test_auth_reliability.py`](../../tests/integration/test_auth_reliability.py) — Auth concurrency, cancellation, lock-release, cache identity
  - [`../../tests/integration/test_ecosystem_domains.py`](../../tests/integration/test_ecosystem_domains.py) — All ecosystem domain services on `MinesweeperClient`
  - [`../../tests/integration/test_player_search.py`](../../tests/integration/test_player_search.py) & [`../../tests/integration/test_player_profile.py`](../../tests/integration/test_player_profile.py) & [`../../tests/integration/test_player_stats_and_batch.py`](../../tests/integration/test_player_stats_and_batch.py)
  - [`../../tests/integration/test_v030_expansion.py`](../../tests/integration/test_v030_expansion.py), [`../../tests/integration/test_v040_advanced.py`](../../tests/integration/test_v040_advanced.py), [`../../tests/integration/test_v090_reliability.py`](../../tests/integration/test_v090_reliability.py)
- **Unit & Schema-Known Mock Suites (`tests/unit/`)**:
  - [`../../tests/unit/test_auth_2fa.py`](../../tests/unit/test_auth_2fa.py) — `SignInWS` + `User2faWS` challenge flow
  - [`../../tests/unit/test_v010_coverage.py`](../../tests/unit/test_v010_coverage.py) — `SCHEMA_KNOWN` read-only endpoints across Arena, Marketplace, Championship, Events, Equipment, and Multiplayer
  - [`../../tests/unit/test_v060_full_coverage.py`](../../tests/unit/test_v060_full_coverage.py), [`../../tests/unit/test_v070_models_and_events.py`](../../tests/unit/test_v070_models_and_events.py), [`../../tests/unit/test_v080_dx_and_cli.py`](../../tests/unit/test_v080_dx_and_cli.py)
