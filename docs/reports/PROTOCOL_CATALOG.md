# Minesweeper Online — Protocol Catalog

Complete static and runtime-assisted protocol catalog for all **250** WebSocket RPC controllers, **47** typed response/push events, **9** protocol/control events, and **5** client-routed server roles.

## Deliverables

| File | Description |
| :--- | :--- |
| [CONTROLLER_CATALOG.md](CONTROLLER_CATALOG.md) | Summary and index of all 250 RPC controllers |
| [ROLE_MAPPING.md](ROLE_MAPPING.md) | 5 client-routed roles (`main`, `chat`, `game`, `watcher`, `hint`) and routing logic |
| [RPC_LIFECYCLE.md](RPC_LIFECYCLE.md) | Request ID generation, correlation, null IDs, timeouts, and callback lifecycle |
| [ERROR_CATALOG.md](ERROR_CATALOG.md) | Observed and static error handling (`server_error`, `connect_error`, `session_revoked`, etc.) |
| [UNKNOWN_AND_UNRESOLVED.md](UNKNOWN_AND_UNRESOLVED.md) | Partial mappings (24), unknown comm class (1), and unobserved runtime surfaces |
| [REQUEST_SCHEMAS.json](../../protocol/REQUEST_SCHEMAS.json) | Extracted request schemas for all 250 controllers |
| [RESPONSE_SCHEMAS.json](../../protocol/RESPONSE_SCHEMAS.json) | Extracted response schemas and event bindings for all 250 controllers |
| [EVENT_CATALOG.json](../../protocol/EVENT_CATALOG.json) | All 47 typed events and 9 protocol events |
| `controllers/<Controller>.json` | Individual structured JSON record for each of the 250 controllers |
| [analysis/STATIC_CALL_GRAPH.json](../../protocol/analysis/STATIC_CALL_GRAPH.json) | Complete static call-site graph across `assets/index-1064.js` |
| [analysis/CONTROLLER_ROLE_MAP.json](../../protocol/analysis/CONTROLLER_ROLE_MAP.json) | Role-to-controller mapping |
| [analysis/CONTROLLER_EVIDENCE.json](../../protocol/analysis/CONTROLLER_EVIDENCE.json) | Declaration, call-site, and runtime evidence index |
| [analysis/SCHEMA_COVERAGE.json](../../protocol/analysis/SCHEMA_COVERAGE.json) | Machine-readable coverage summary |
