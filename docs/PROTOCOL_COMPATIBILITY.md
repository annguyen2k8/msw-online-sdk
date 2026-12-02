# Protocol Compatibility

## Verified Transport & Framing
- **Engine.IO**: v4 (`0` OPEN, `2` PING, `3` PONG, `4` MESSAGE, `1` CLOSE; text frames only).
- **Socket.IO**: v5 (`0` CONNECT, `1` DISCONNECT, `2` EVENT, `3` ACK, `4` CONNECT_ERROR; path `/mine-websocket`).
- **Client Build**: `1064` (`["request", [controller, req, reqId, 1064]]`).

## Canonical Evidence & Verification Boundaries
Tracked canonically in [`../evidence/EVIDENCE_REGISTRY.json`](../evidence/EVIDENCE_REGISTRY.json) and [`../discovery/COVERAGE_MATRIX.md`](../discovery/COVERAGE_MATRIX.md):
- **Live-captured & response-verified (`10`)**: `GetRanksTableWS`, `CheckActiveArenaWS`, `GetActiveDuelWS`, `GetPvpDataWS`, `GetContactsWS`, `GetGuidesWS`, `GetHofTableWS`, `GetHelpPageWS`, `GetTalentsDataWS`, `GetQuestsWS` (`capture_available=true` in `evidence/LIVE_VERIFIED/`).
- **Runtime-response-verified without saved raw capture (`30`)**: Verified during SDK v0.1.2–v0.4.0 with `response_schema.fields` recorded in `protocol/controllers/*.json` (`runtime_response_verified=true, capture_available=false`, total **40** `runtime-response-verified`).
- **Static-only (`210`)**: Includes `25` SDK-wrapped (`IMPLEMENTED` / `MOCK_VERIFIED`) controllers and `185` unwrapped controllers (`SCHEMA_KNOWN`, `BLOCKED`, or `UNSUPPORTED`).
- **Parameterless Rule**: Controllers with `request_kind == "null"` strictly enforce `req = None` (`null` in JSON) to avoid `server_error`.
- **Binary Transport**: Not observed on `minesweeper.online`; `BINARY_EVENT` / `BINARY_ACK` are explicitly rejected with `ProtocolError`.


## Server Selection & Failover

- Discovery source: `protocol/websocket/topology.json` (no hard-coded runtime list).
- `ClientConfig.server_selection` controls `auto|manual|preferred`, preferred node, probe count/timeout/kind, failure threshold, hysteresis margin, cooldown, and max failovers.
- Automatic failover is **opt-in by behavior only for eligible, non-identity-bound roles**. It triggers after reconnect exhaustion; it does not resend pending RPCs.
- **Refused automatically**: `main`/`hint` (identity-bound by `userId % shard`), `game` (explicit regional node), manual mode, pending RPCs on current node, cooldown active, failover limit reached, or no healthy candidate.
- Session portability across servers is **not assumed**. The SDK does not restore/migrate authenticated session to another server without evidence; identity-bound roles remain pinned.
- Ambiguous auth/2FA timeout rules remain unchanged: never auto-resubmit OTP; pending 2FA challenge stays in-memory for same-process recovery.
