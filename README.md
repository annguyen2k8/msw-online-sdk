# Minesweeper Online — Python SDK & Protocol Reconnaissance

Async Python 3.14 client SDK (`minesweeper_sdk`), offline protocol inspector, and reproducible protocol reconnaissance for `https://minesweeper.online/` (client build `1064`, observed `2026-11-26T18:08:44Z` – `2026-11-26T18:14:17Z`).

## Repository Architecture

```text
.
├── src/minesweeper_sdk/   # Python SDK source (import name: minesweeper_sdk)
├── docs/                  # User-facing SDK guides + internal reports in docs/reports/
├── protocol/              # Normalized HTTP API, WebSocket definitions, schemas, routers, runtime metadata
├── discovery/             # Raw extraction snippets, ecosystem research, and master inventory
├── evidence/              # Protocol evidence classified into STATIC_VERIFIED, MOCK_VERIFIED, LIVE_VERIFIED
├── examples/              # Runnable examples organized by domain
├── tests/                 # Unit, integration, protocol tests, and shared path fixtures
├── scripts/               # Extraction, build, comparison, inspection, and validation utilities
├── assets/                # Downloaded static site bundles (build 1064)
├── pyproject.toml         # Package metadata, src/ discovery, pytest, and strict mypy config
├── CHANGELOG.md           # Release history
└── README.md              # Project overview
```

## Python Client SDK (`minesweeper_sdk`)

- [Documentation Index](docs/README.md) — Overview of user guides vs. internal reports
- [Quickstart](docs/QUICKSTART.md) — Installation, CLI (`minesweeper-sdk`), and async client usage
- [Authentication Guide](docs/AUTHENTICATION_GUIDE.md) — Interactive login, 2FA (`User2faWS`), `session_id` metadata, and opt-in session persistence/restoration (`MinesweeperClient.from_session_file()`)
- [API Reference](docs/API_REFERENCE.md) — Public classes, domain services, typed events, and exception hierarchy
- [Protocol Compatibility](docs/PROTOCOL_COMPATIBILITY.md) — Supported Engine.IO/Socket.IO features and evidence boundaries
- [Security](docs/SECURITY.md) — Secret redaction, controller safety gating, and session cleanup
- [Changelog](CHANGELOG.md) — Release history
- [Runnable Examples](examples/README.md) — Domain-grouped examples (`examples/auth/`, `examples/player/`, `examples/events/`, `examples/domains/`, and [`examples/offline_capabilities.py`](examples/offline_capabilities.py))

## Reconnaissance & Protocol Deliverables

| Document | Description |
| :--- | :--- |
| [EXECUTIVE_SUMMARY.md](docs/reports/EXECUTIVE_SUMMARY.md) | High-level findings, counts, and architectural overview |
| [ARCHITECTURE.md](docs/reports/ARCHITECTURE.md) | Distributed server topology, frontend stack, and transport design |
| [API_CATALOG.md](docs/reports/API_CATALOG.md) | Verified HTTP endpoints and 250 WebSocket RPC controllers |
| [WEBSOCKET_PROTOCOL.md](docs/reports/WEBSOCKET_PROTOCOL.md) | Socket.IO / Engine.IO v4 handshake, RPC framing, push events, heartbeat |
| [ROUTE_MAP.md](docs/reports/ROUTE_MAP.md) | 204 SPA routes, 280 sitemap URLs, and SSR vs. SPA behavior |
| [AUTHENTICATION.md](docs/reports/AUTHENTICATION.md) | `/authorize` bootstrap, `connect.sid`, `ticket` / `session` lifecycle |
| [DATA_SCHEMAS.md](docs/reports/DATA_SCHEMAS.md) | Observed JSON schemas, RPC frames, and compiled enums |
| [SECURITY_OBSERVATIONS.md](docs/reports/SECURITY_OBSERVATIONS.md) | HTTP security headers, cookie flags, CORS, and exposure notes |
| [DISCOVERY_METHODOLOGY.md](docs/reports/DISCOVERY_METHODOLOGY.md) | Passive & non-destructive inspection workflow and tooling |
| [FINDINGS_AND_LIMITATIONS.md](docs/reports/FINDINGS_AND_LIMITATIONS.md) | Confidence classification, verification coverage, and gaps |
| [COVERAGE_MATRIX.md](discovery/COVERAGE_MATRIX.md) | Complete 250-controller protocol & SDK coverage matrix |
| [inventory.json](discovery/inventory.json) | Machine-readable master inventory |
| [Evidence Index](evidence/README.md) | Protocol evidence tiers (`STATIC_VERIFIED`, `MOCK_VERIFIED`, `LIVE_VERIFIED`) |

## Reproducibility & Validation

```bash
python3 scripts/extract_all.py
python3 scripts/build_and_validate.py
python3 scripts/validate_repo.py
python3 scripts/validate_protocol.py
python3 scripts/validate_runtime.py
python3 -m pytest -q
```

## Server selection & failover

```python
from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig

cfg = ClientConfig(
    server_selection=ServerSelectionConfig(
        mode="auto",               # auto | manual | preferred
        preferred_server="chat1",  # used in preferred mode
        probe_count=2,
        probe_timeout=3.0,
        probe_kind="ws_handshake", # or http_ping
        failure_threshold=2,
        switch_margin_ms=75.0,
        cooldown_seconds=30.0,
        max_failovers=3,
    )
)

async with MinesweeperClient(cfg) as client:
    await client.connect(role="chat")
    decision = await client.select_server("chat")
    print(decision.selected_node, decision.reason)
    # Manual failover attempt (safe; may refuse)
    result = await client.failover_role("chat")
    print(result.switched, result.reason)
```

- **Discovery**: from `protocol/websocket/topology.json`; no hard-coded runtime server list.
- **Auto-failover eligible**: only non-identity-bound roles where safe (currently `chat`, `watcher` when policy allows). `main`/`hint` are identity-bound (`userId` shard); `game` requires explicit regional node.
- **Refused**: pending RPCs on current node, cooldown/failover limit, manual mode, no healthy candidate, identity-bound/game roles.
- **Safety**: no resend of pending/ambiguous requests; no OTP auto-resubmit; session portability across servers not assumed.
