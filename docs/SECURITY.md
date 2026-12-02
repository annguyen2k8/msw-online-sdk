# Security Policy & Practices

1. **No Embedded Credentials**: `minesweeper_sdk` never embeds passwords, cookies, session tokens, or authorization tickets.
2. **In-Memory Secret Redaction**: `SessionState.__repr__()` and `EngineIOHandshake.__repr__()` redact `session_token`, `ticket`, and `sid`.
3. **Explicit Session Cleanup**: `MinesweeperClient.close()` and `SessionState.clear()` wipe transient tokens and close all role WebSockets.
4. **Controller Safety Gating**: Administrative, moderation, account-deletion, withdrawal, payment, and `sensitiveRequest` controllers are blocked by default (`UnsafeControllerError`).
5. **No Bypass or Replay**: The SDK only supports authorized sessions belonging to its operator and does not implement auth bypass, brute-force, or arbitrary replay.
