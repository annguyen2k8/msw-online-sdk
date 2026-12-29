# Minesweeper Online — Python SDK & Protocol Reconnaissance

Async Python 3.14 client SDK (`minesweeper_sdk`), offline protocol inspector, and reproducible protocol reconnaissance for `https://minesweeper.online/` (client build `1064` baseline observed `2026-11-26T18:08:44Z` – `2026-11-26T18:14:17Z`, synced to build `1089` catalog with `254` WebSocket controllers).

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
- [Quickstart](docs/QUICKSTART.md) — Installation, CLI (`msw-sdk`), and async client usage
- [Authentication Guide](docs/AUTHENTICATION_GUIDE.md) — Interactive login, 2FA (`User2faWS`), `session_id` metadata, and opt-in session persistence/restoration (`MinesweeperClient.from_session_file()`)
- [API Reference](docs/API_REFERENCE.md) — Public classes, domain services, typed events, and exception hierarchy
- [Write API Assessment & Safety Policy v2](docs/WRITE_API_ASSESSMENT.md) — `WritePolicyConfig` / `WriteRiskTier` gating, all 155 non-read controllers, and reclassification of former `Unknown` controllers (`0` remaining)
- [Protocol Compatibility](docs/PROTOCOL_COMPATIBILITY.md) — Supported Engine.IO/Socket.IO features and evidence boundaries
- [Security](docs/SECURITY.md) — Secret redaction, controller safety gating, and session cleanup
- [Changelog](CHANGELOG.md) — Release history
- [Runnable Examples](examples/README.md) — Domain-grouped examples (`examples/auth/`, `examples/player/`, `examples/events/`, `examples/domains/`, and [`examples/offline_capabilities.py`](examples/offline_capabilities.py))

SDK behavior notes:
- Auto-discovers frontend build from homepage `index-{build}.js` (with cache/single-flight/fallback) when `client_version` is default and `auto_resolve_client_version=True`; explicit custom `client_version` is preserved.
- On `OldVersionEvent`, SDK marks stale, attempts one homepage refresh, updates active version atomically on change, preserves original RPC error, and requires caller to explicitly retry. It never auto-retries `SignInWS`/2FA/RPC replay.

Official CLI (`msw-sdk`): `msw-sdk --help` for command tree. Supports explicit session save/restore/inspect, JSON output (`--json`), read-only profile queries, and offline protocol inspection (`msw-sdk info`, `msw-sdk inspect`). Legacy `minesweeper-sdk` is deprecated (kept temporarily for backward compatibility). See [docs/CLI.md](docs/CLI.md).

## Reconnaissance & Protocol Deliverables

| Document | Description |
| :--- | :--- |
| [EXECUTIVE_SUMMARY.md](docs/reports/EXECUTIVE_SUMMARY.md) | High-level findings, counts, and architectural overview |
| [ARCHITECTURE.md](docs/reports/ARCHITECTURE.md) | Distributed server topology, frontend stack, and transport design |
| [API_CATALOG.md](docs/reports/API_CATALOG.md) | Verified HTTP endpoints and 254 WebSocket RPC controllers |
| [WEBSOCKET_PROTOCOL.md](docs/reports/WEBSOCKET_PROTOCOL.md) | Socket.IO / Engine.IO v4 handshake, RPC framing, push events, heartbeat |
| [ROUTE_MAP.md](docs/reports/ROUTE_MAP.md) | 204 SPA routes, 280 sitemap URLs, and SSR vs. SPA behavior |
| [AUTHENTICATION.md](docs/reports/AUTHENTICATION.md) | `/authorize` bootstrap, `connect.sid`, `ticket` / `session` lifecycle |
| [DATA_SCHEMAS.md](docs/reports/DATA_SCHEMAS.md) | Observed JSON schemas, RPC frames, and compiled enums |
| [SECURITY_OBSERVATIONS.md](docs/reports/SECURITY_OBSERVATIONS.md) | HTTP security headers, cookie flags, CORS, and exposure notes |
| [DISCOVERY_METHODOLOGY.md](docs/reports/DISCOVERY_METHODOLOGY.md) | Passive & non-destructive inspection workflow and tooling |
| [FINDINGS_AND_LIMITATIONS.md](docs/reports/FINDINGS_AND_LIMITATIONS.md) | Confidence classification, verification coverage, and gaps |
| [COVERAGE_MATRIX.md](discovery/COVERAGE_MATRIX.md) | Complete 254-controller protocol & SDK coverage matrix |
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

## Server discovery & selection (redesign)

```python
from minesweeper_sdk import ClientConfig, MinesweeperClient, ServerSelectionConfig

cfg = ClientConfig(
    server_selection=ServerSelectionConfig(
        mode="auto",            # auto/_best | manual | preferred
        probe_kind="http_ping", # frontend-observed: GET /ping, 6s, body "OK"
        probe_timeout=6.0,
        persist_preference=False,
    )
)

async with MinesweeperClient(cfg) as client:
    # User-facing selectable game servers only (role==game && continent!=null)
    for s in client.servers.list_game_servers():
        print(s.node_id, s.name, s.continent)

    # Preference + controlled reinit (no fake RPC, no session file mutation)
    decision = await client.set_game_server("_best", apply=False)
    print(decision.selected_node, decision.resolved_instance, decision.reason)
```

- **Catalog**: `GameServerCatalog` from `fe.a93` topology; separates selectable game nodes from role endpoints and extra instances (`continent:null`).
- **Role endpoints**: `RoleEndpointResolver` keeps verified mappings (`main/hint/chat/watcher/game`) separate from user-facing region selection.
- **Selection**: `ServerSelectionPolicy` implements `_best` geo ranking, staggered `/ping` probes, manual/preferred, and instance resolution `userId%allowedInstances` with `maintenanceFor` exclusion.
- **Safety**: no automatic failover (identity-bound/session portability UNKNOWN); no resend of ambiguous/state-changing requests; no session file read/write by selection.
