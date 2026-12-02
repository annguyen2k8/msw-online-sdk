# Engineering Hardening Audit (`minesweeper-sdk 0.1.1`)

## Bugs Discovered & Fixes Implemented

1. **Packaging Gap — Missing Protocol Data in Wheel (Critical)**:
   - *Finding*: `0.1.0` wheel did not bundle `protocol/` JSONs, causing `MinesweeperClient()` and `minesweeper-sdk inspect` to load `0` controllers when installed outside the repo directory.
   - *Fix*: Bundled all 250 controller JSONs + `EVENT_CATALOG.json`, `REQUEST_SCHEMAS.json`, and `RESPONSE_SCHEMAS.json` under `minesweeper_sdk/_protocol_data/protocol/` and updated `_default_protocol_root()` in [config.py](../../src/minesweeper_sdk/config.py) and `[tool.setuptools.package-data]` in [pyproject.toml](../../pyproject.toml). Verified in an isolated venv outside the repo.

2. **Per-Node Rate Limiter Race Condition**:
   - *Finding*: `RPCDispatcher.call()` read and updated `_last_sent_at[node]` without synchronization, allowing concurrent callers to burst simultaneously.
   - *Fix*: Added per-node `asyncio.Lock` (`_rate_locks[node]`) in [rpc/dispatcher.py](../../src/minesweeper_sdk/rpc/dispatcher.py) so concurrent callers serialize fairly. Note: the `125ms` non-game interval is a conservative client-side policy matching `y.r188` in `assets/index-1064.js`, not a verified server requirement.

3. **Request ID Collision & Send-Failure Future Leak**:
   - *Finding*: `RequestIdAllocator` could overwrite an in-flight `(node, req_id)` on wrap, and `send_event()` errors leaked pending futures.
   - *Fix*: Added `PendingRequestTracker.allocate_and_register()` in [rpc/correlation.py](../../src/minesweeper_sdk/rpc/correlation.py) to skip in-flight IDs (raising `ProtocolError` if all 9,001 IDs are exhausted) and `except BaseException:` cleanup in [rpc/dispatcher.py](../../src/minesweeper_sdk/rpc/dispatcher.py).

4. **Engine.IO Heartbeat Timeout & Reconnect Safety**:
   - *Finding*: `_ws.receive()` had no timeout, causing silent network drops to hang; `_attempt_reconnect()` lacked a concurrency lock and could reuse expired tickets.
   - *Fix*: Enforced `heartbeat_timeout_seconds = (ping_interval_ms + ping_timeout_ms) / 1000.0` from the Engine.IO `OPEN` handshake, added `_reconnect_lock`, checked `auth_is_expired()` before reconnecting, and cleared `RoleConnection.authorized` immediately on disconnect ([transport/websocket.py](../../src/minesweeper_sdk/transport/websocket.py), [roles/connection.py](../../src/minesweeper_sdk/roles/connection.py)).

5. **Overly Permissive Controller Safety Classification**:
   - *Finding*: `0.1.0` classified 182 controllers as `is_safe_public=True`, including state-changing mutations and account operations.
   - *Fix*: Implemented 6-tier `SafetyClass` in [models.py](../../src/minesweeper_sdk/models.py) and [schemas/loader.py](../../src/minesweeper_sdk/schemas/loader.py): `PublicReadOnly` (72), `SessionScoped` (19), `StateChanging` (74, gated behind `allow_state_changing=True`), `Sensitive` (21), `Administrative` (47), `Unknown` (17).

6. **Idempotent Shutdown & Payload Size Guard**:
   - *Fix*: Made `MinesweeperClient.close()` idempotent ([client.py](../../src/minesweeper_sdk/client.py)) and added `max_payload_bytes` + JSON serializability validation in [schemas/validator.py](../../src/minesweeper_sdk/schemas/validator.py).
