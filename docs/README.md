# Documentation Index

Documentation is organized into **user-facing SDK guides** (`docs/`) and **internal reconnaissance, protocol analysis, and engineering audit reports** (`docs/reports/`).

## User-Facing SDK Documentation

| Document | Purpose |
| :--- | :--- |
| [QUICKSTART.md](QUICKSTART.md) | Installation, offline protocol inspector, and async client quickstart |
| [CLI.md](CLI.md) | Official `msw-sdk` command tree, JSON contract, exit codes, and session safety |
| [API_REFERENCE.md](API_REFERENCE.md) | Public classes, domain services, typed events, CLI commands, and exceptions |
| [AUTHENTICATION_GUIDE.md](AUTHENTICATION_GUIDE.md) | Guest bootstrap, login, 2FA (`User2faWS`), and opt-in session persistence |
| [PROTOCOL_COMPATIBILITY.md](PROTOCOL_COMPATIBILITY.md) | Supported Engine.IO/Socket.IO framing and live vs. static evidence boundaries |
| [SECURITY.md](SECURITY.md) | Secret redaction, controller safety gating, and session cleanup |
| [WRITE_API_ASSESSMENT.md](WRITE_API_ASSESSMENT.md) | Safety Policy v2, Write API risk-tier assessment (`155` non-read controllers, `0` `Unknown`), and trading preconditions |

## Internal Research, Protocol & Audit Reports (`docs/reports/`)

### Reconnaissance & Architecture
- [EXECUTIVE_SUMMARY.md](reports/EXECUTIVE_SUMMARY.md) — High-level reconnaissance findings and counts
- [ARCHITECTURE.md](reports/ARCHITECTURE.md) — Distributed server topology, frontend stack, and transport design
- [API_CATALOG.md](reports/API_CATALOG.md) — Verified HTTP endpoints and 250 WebSocket RPC controllers
- [WEBSOCKET_PROTOCOL.md](reports/WEBSOCKET_PROTOCOL.md) — Socket.IO / Engine.IO v4 handshake, RPC framing, push events
- [ROUTE_MAP.md](reports/ROUTE_MAP.md) — 204 SPA routes and 280 sitemap URLs
- [AUTHENTICATION.md](reports/AUTHENTICATION.md) — `/authorize` bootstrap, `connect.sid`, and ticket/session lifecycle
- [DATA_SCHEMAS.md](reports/DATA_SCHEMAS.md) — Observed JSON schemas, RPC frames, and compiled enums
- [SECURITY_OBSERVATIONS.md](reports/SECURITY_OBSERVATIONS.md) — HTTP security headers, cookie flags, and CORS notes
- [DISCOVERY_METHODOLOGY.md](reports/DISCOVERY_METHODOLOGY.md) — Passive inspection workflow and tooling
- [FINDINGS_AND_LIMITATIONS.md](reports/FINDINGS_AND_LIMITATIONS.md) — Confidence classification and verification gaps

### Protocol Catalog & Runtime Verification
- [PROTOCOL_CATALOG.md](reports/PROTOCOL_CATALOG.md) — Protocol catalog overview (`protocol/`)
- [CONTROLLER_CATALOG.md](reports/CONTROLLER_CATALOG.md) — Index of all 250 RPC controllers
- [ROLE_MAPPING.md](reports/ROLE_MAPPING.md) — Client-routed server roles (`main`, `chat`, `game`, `watcher`, `hint`)
- [RPC_LIFECYCLE.md](reports/RPC_LIFECYCLE.md) — Request ID generation, correlation, and timeouts
- [ERROR_CATALOG.md](reports/ERROR_CATALOG.md) — Observed and static error handling
- [UNKNOWN_AND_UNRESOLVED.md](reports/UNKNOWN_AND_UNRESOLVED.md) — Partial mappings and unobserved surfaces
- [RUNTIME_VERIFICATION.md](reports/RUNTIME_VERIFICATION.md) — Runtime WebSocket verification overview
- [ENVIRONMENT_AUDIT.md](reports/ENVIRONMENT_AUDIT.md) — Termux/Python/Node runtime capability audit
- [CAPTURE_METHODOLOGY.md](reports/CAPTURE_METHODOLOGY.md) — Reproducible `aiohttp` WSS capture and redaction pipeline
- [CONNECTION_LIFECYCLE.md](reports/CONNECTION_LIFECYCLE.md) — Observed Engine.IO v4 / Socket.IO v5 connection lifecycle
- [PROTOCOL_COMPARISON.md](reports/PROTOCOL_COMPARISON.md) — Runtime wire format vs. static baseline comparison
- [COVERAGE_REPORT.md](reports/COVERAGE_REPORT.md) — Runtime controller, event, and node verification counts

### Engineering & Quality Audits
- [COMPATIBILITY_MATRIX.md](reports/COMPATIBILITY_MATRIX.md) — Runtime environment and protocol interoperability matrix
- [HARDENING_AUDIT.md](reports/HARDENING_AUDIT.md) — Packaging, concurrency, correlation, and safety hardening audit
- [SECURITY_REVIEW.md](reports/SECURITY_REVIEW.md) — 6-tier `SafetyClass` controller audit and session controls
- [TEST_COVERAGE.md](reports/TEST_COVERAGE.md) — Test suite breakdown and wheel verification report
- [POST_MIGRATION_AUDIT.md](reports/POST_MIGRATION_AUDIT.md) — Post-migration repository audit and SDK production-readiness assessment

## Discovery & Evidence Artifacts
- [Ecosystem Feature Map](../discovery/FEATURE_MAP.md) & [250-Controller Coverage Matrix](../discovery/COVERAGE_MATRIX.md)
- [Evidence Classification Index](../evidence/README.md) (`STATIC_VERIFIED`, `MOCK_VERIFIED`, `LIVE_VERIFIED`)
- [Runnable Examples Index](../examples/README.md)

## Server discovery / selection (redesign)
- API: `ClientConfig.server_selection`, `client.game_server_catalog`, `client.role_endpoint_resolver`, `client.server_selection_policy`, `client.select_server()`, `client.set_game_server()`, `client.reinitialize_server_context()`, `client.servers.*`.
- Selectable game nodes only: `role=="game" && continent!=null`; extra instances (`continent:null`) are not independent regions.
- No automatic failover; `failover_role()` is compatibility shim. No fake server-change RPC, no session-file mutation, no OTP auto-resubmit. Session portability UNKNOWN.
