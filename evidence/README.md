# Protocol Evidence

All protocol evidence is organized into three explicit verification tiers so static extraction, local mock verification, and live server observations are never conflated.

## Verification Tiers

| Directory | Classification | Scope & Meaning |
| :--- | :--- | :--- |
| [`STATIC_VERIFIED/`](STATIC_VERIFIED/README.md) | `STATIC_VERIFIED` | Evidence extracted directly from client bundle `assets/index-1064.js` (build `1064`), static schemas, call graphs, and DOM/route definitions. |
| [`MOCK_VERIFIED/`](MOCK_VERIFIED/README.md) | `MOCK_VERIFIED` | Behavior verified deterministically against local `aiohttp` mock Engine.IO v4 / Socket.IO v5 servers and stubbed RPC transports in `tests/`. |
| [`LIVE_VERIFIED/`](LIVE_VERIFIED/README.md) | `LIVE_VERIFIED` | Redacted HTTP headers, `/authorize` bootstrap responses, HTML/sitemap/robots snapshots, and live WebSocket frame captures observed against `minesweeper.online`. |

## Runtime profile fixture pipeline (M16)

- [`PROFILE_RUNTIME_FIXTURE_TEMPLATE.json`](PROFILE_RUNTIME_FIXTURE_TEMPLATE.json): M15 redacted runtime fixture template (not runtime evidence).
- [`RUNTIME_PROFILE_EVIDENCE_GUIDE.md`](RUNTIME_PROFILE_EVIDENCE_GUIDE.md): local-only guide for importing/redacting/validating user-supplied profile runtime fixtures. The pipeline never logs in, never captures network traffic, and never auto-promotes fixtures to `runtime_verified`.
