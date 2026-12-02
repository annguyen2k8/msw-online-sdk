# Live-Verified Evidence (`LIVE_VERIFIED`)

Redacted non-destructive observations collected directly from `https://minesweeper.online/` and `wss://<node>.minesweeper.online/mine-websocket/`.

## Captured Artifacts

### HTTP Discovery & Bootstrap Evidence
- [`homepage.html`](homepage.html) & [`homepage_headers.txt`](homepage_headers.txt) — `GET /` SSR HTML and response headers
- [`authorize_redacted.json`](authorize_redacted.json) & [`authorize_headers.txt`](authorize_headers.txt) — `GET /authorize` redacted session/ticket payload and headers
- [`socketio_handshake_headers.txt`](socketio_handshake_headers.txt) — Engine.IO v4 / Socket.IO polling handshake headers
- [`robots.txt`](robots.txt) & [`robots_headers.txt`](robots_headers.txt) — Crawler policy
- [`sitemap.xml`](sitemap.xml) & [`sitemap_headers.txt`](sitemap_headers.txt) — `280` public sitemap URLs

### Live WebSocket Frame Captures
- [`raw_capture_redacted.json`](raw_capture_redacted.json) — `51` redacted Engine.IO v4 / Socket.IO v5 frames across `main5`, `chat1`, `watcher1`, and `lon2`
- [`selective_verification_redacted.json`](selective_verification_redacted.json) — Follow-up 6-second selective read-only RPC verification on `main7` (`GetGuidesWS`, `GetHofTableWS`, `GetHelpPageWS`, `GetTalentsDataWS`, `GetQuestsWS`)

Normalized runtime metadata derived from these captures resides in [`../../protocol/runtime/`](../../protocol/runtime/).
