# Runtime Environment Audit

Audited via [../scripts/runtime_environment_check.py](../../scripts/runtime_environment_check.py) (output: [environment_audit.json](../../protocol/runtime/environment_audit.json)).

## Observed Environment

- **Platform**: `Android-16-aarch64-64bit-ELF` (Termux)
- **Python**: `3.14.10` (`aiohttp 3.14.5`, `httpx 0.28.1`, `curl_cffi 0.16.3` installed; `playwright`, `selenium`, `websockets`, `python-socketio` not installed)
- **Node.js**: `v24.22.3` (`npm 12.2.3`)
- **Browsers & CDP**: No desktop browser (`chromium`, `chromium-browser`, `google-chrome`, `firefox`) installed in Termux; no CDP listener on `127.0.0.1:9222`, `9223`, or `9229`.

## Selected Verification Approach

Because no desktop browser, Playwright, or CDP endpoint is available in Termux, runtime verification was performed using a **direct Engine.IO v4 / Socket.IO v5 WebSocket client (`aiohttp 3.14.5`)** in [../scripts/runtime_capture.py](../../scripts/runtime_capture.py):
1. Bootstraps a legitimate, authorized guest session via `GET https://minesweeper.online/authorize`.
2. Connects over `wss://<node>.minesweeper.online/mine-websocket/?EIO=4&transport=websocket`.
3. Performs the exact Socket.IO `CONNECT` (`40{ticket, session}`) handshake, heartbeat (`2`/`3` and `420["p"]`), read-only public RPCs, and graceful disconnect/reconnect.
