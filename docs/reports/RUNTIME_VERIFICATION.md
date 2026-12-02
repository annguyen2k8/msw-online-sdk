# Runtime WebSocket Verification

Runtime verification extension of the `minesweeper.online` reconnaissance project, extending the static baseline (`assets/index-1064.js`, build `1064`) without replacing it.

## Deliverables

| File | Description |
| :--- | :--- |
| [ENVIRONMENT_AUDIT.md](ENVIRONMENT_AUDIT.md) | Android/Termux browser, CDP, Python, and Node.js audit |
| [CAPTURE_METHODOLOGY.md](CAPTURE_METHODOLOGY.md) | Reproducible `aiohttp` WSS capture and redaction pipeline |
| [CONNECTION_LIFECYCLE.md](CONNECTION_LIFECYCLE.md) | Observed Engine.IO v4 / Socket.IO v5 handshake, auth, heartbeat, disconnect/reconnect |
| [PROTOCOL_COMPARISON.md](PROTOCOL_COMPARISON.md) | Runtime wire format vs. static baseline comparison & discrepancies |
| [COVERAGE_REPORT.md](COVERAGE_REPORT.md) | Exact controller, event, and node verification counts |
| [FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json) | Normalized inventory of 51 captured WebSocket frames |
| [RPC_VERIFICATION.json](../../protocol/runtime/RPC_VERIFICATION.json) | Classification of all 250 static RPC controllers |
| [EVENT_VERIFICATION.json](../../protocol/runtime/EVENT_VERIFICATION.json) | Verification of 47 typed events and 9 protocol events |
| [environment_audit.json](../../protocol/runtime/environment_audit.json) | Machine-readable environment audit |
| [raw_capture_redacted.json](../../evidence/LIVE_VERIFIED/raw_capture_redacted.json) | Redacted raw Engine.IO/Socket.IO frame capture |
