# Findings and Limitations

## Classification of Findings

- **Verified (Live HTTP/Handshake Observed)**:
  - 11 HTTP endpoints/categories (`/`, SPA fallback routes, `/authorize`, root `/ping`, subdomain `/ping` on 9 nodes, `/mine-websocket/` Engine.IO v4 polling handshake, `robots.txt`, `sitemap.xml`, `en.webmanifest`, `browserconfig.xml`, static `-1064` bundles).
  - HTTP response headers, `connect.sid` cookie attributes, `access-control-allow-origin: *` on `main1`.
  - `/authorize` JSON schema for a fresh guest session.
- **Discovered (Static Bundle Evidence, Not Executed Live)**:
  - 250 WebSocket RPC controllers (`class extends _`) and their role assignments.
  - 47 typed WebSocket event classes (`class extends Z`) and 9 Socket.IO lifecycle/protocol events.
  - 76 production server nodes in `fe.a93.production` (9 verified via `/ping`, 67 unprobed to avoid unnecessary traffic).
  - 204 SPA routes in `r202` (4 verified via HTTP `GET`).
  - Request parameter keys for 233 of 250 WS controllers via static call-site extraction.
- **Inferred**:
  - `http1`–`http4` act as backend HTTP origin nodes behind `nginx` (inferred from `http1.minesweeper.online/ping` returning `HTTP 301` to `https://minesweeper.online/ping` and `fe.a93` role `"http"`).
  - `worker1`, `factory1`–`factory4`, and `command1` are internal backend/service nodes not directly targeted by client `y.g187()` role routing.

## Key Limitations

1. **No Headless Browser (Playwright/Chromium) in Environment**: Browser-runtime network capture of an authenticated gameplay session was not possible in this Termux environment; WS RPC request/response payloads beyond `/authorize` and the Engine.IO handshake are documented from static bundle analysis rather than live WS frame captures.
2. **Minified Identifier Obfuscation**: Class/method names in `assets/index-1064.js` are minified (`fe`, `js`, `y`, `u`, `r202`), though controller names, event names, route strings, and JSON keys are preserved verbatim.
3. **Authenticated & Admin Surfaces**: Authenticated-only, payment, and admin/moderation WS controllers were not invoked, in accordance with non-destructive, public-only constraints.
4. **17 WS Controllers Without Static Call-Site Keys**: 17 of 250 controllers had no literal `{...}` object argument at their `new <Class>(...)` call site (e.g., parameterless or variable-passed requests).
