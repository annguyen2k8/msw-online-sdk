# Runtime Capture Methodology

## Pipeline Scripts

1. `python3 scripts/runtime_environment_check.py` -> audits environment into [environment_audit.json](../../protocol/runtime/environment_audit.json).
2. `python3 scripts/runtime_capture.py` -> connects to `main5`, `chat1`, `watcher1`, and `lon2` over WSS, captures 51 frames, and writes [raw_capture_redacted.json](../../evidence/LIVE_VERIFIED/raw_capture_redacted.json).
3. `python3 scripts/normalize_frames.py` -> normalizes frames into [FRAME_INVENTORY.json](../../protocol/runtime/FRAME_INVENTORY.json).
4. `python3 scripts/compare_static_runtime.py` -> compares against static baseline into [RPC_VERIFICATION.json](../../protocol/runtime/RPC_VERIFICATION.json) and [EVENT_VERIFICATION.json](../../protocol/runtime/EVENT_VERIFICATION.json).
5. `python3 scripts/validate_runtime.py` -> validates JSON, Markdown links, static baseline integrity, and redaction.

## Evidence Integrity & Redaction

- Sensitive keys (`session`, `sessionId`, `ticket`, `sid`, `geolocation`, `ip`, `email`, `token`, `userId`) are redacted in-memory to `"<REDACTED>"` before writing [raw_capture_redacted.json](../../evidence/LIVE_VERIFIED/raw_capture_redacted.json).
- Only non-destructive, read-only public RPCs and connection lifecycle probes were executed on a fresh guest session.
