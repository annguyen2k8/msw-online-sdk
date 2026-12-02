# Discovery Methodology

## Constraints & Ethics
- Strictly passive and non-destructive reconnaissance on public interfaces only.
- No authentication bypass, credential brute-forcing, high-volume crawling, or game-state modification.
- Sensitive session cookies and tickets redacted from all saved evidence.

## Phases Executed

1. **Initial HTTP & Metadata Inspection**:
   - Fetched `https://minesweeper.online/`, `robots.txt`, and `sitemap.xml` via `curl` with response headers.
2. **Static Asset & Bundle Analysis**:
   - Downloaded `/js/vendor-1064.js`, `/js/en-1064.js`, `/js/index-1064.js`, `/css/styles-1064.css`, `/img/manifest/en.webmanifest`, and `/img/icons2/browserconfig.xml`.
   - Checked for `.map` source maps (confirmed `HTTP 404`).
   - Used Python regex/AST-pattern scripts ([scripts/extract_all.py](../../scripts/extract_all.py)) to extract `fe.a93`, `r202` routes, `class extends _` WS controllers, `class extends Z` WS events, `u` auth logic, and `js`/`y` Socket.IO transport logic.
3. **Targeted Live Interface Verification**:
   - Probed `/authorize` with a fresh guest request (`d=recon01`) to verify response headers and JSON schema.
   - Probed `/ping` across 9 representative subdomains (`main1`, `assist1`, `http1`, `watcher1`, `chat1`, `hint1`, `lon2`, `new1`, `tok2`) and root `/ping`.
   - Probed SPA fallback behavior on `/new-game`, `/ranking`, `/help/gameplay`, `/logout`, `/api`.
   - Verified Engine.IO v4 handshake on `https://main1.minesweeper.online/mine-websocket/?EIO=4&transport=polling`.
4. **Normalization & Validation**:
   - Built normalized JSON artifacts and `inventory.json` via [scripts/build_and_validate.py](../../scripts/build_and_validate.py) and validated all deliverables via [scripts/validate_repo.py](../../scripts/validate_repo.py).
