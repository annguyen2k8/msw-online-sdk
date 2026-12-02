# Security Review (`minesweeper-sdk 0.1.1`)

## Controller Safety Reclassification (250 Total)

| SafetyClass | Count | Default SDK Policy |
| :--- | :---: | :--- |
| `PublicReadOnly` | **72** | Allowed on authorized session |
| `SessionScoped` | **19** | Allowed on authorized session |
| `StateChanging` | **74** | **Blocked** unless `allow_state_changing=True` |
| `Sensitive` | **21** | **Blocked** unless `allow_unsafe_controllers=True` |
| `Administrative` | **47** | **Blocked** unless `allow_unsafe_controllers=True` |
| `Unknown` | **17** | **Blocked** unless `allow_unsafe_controllers=True` |

## Session, Credential & Transport Controls

- No hardcoded credentials, cookies, or live tokens in source or Git history.
- `SessionState.__repr__()` and `EngineIOHandshake.__repr__()` redact `session_token`, `ticket`, and `sid`.
- Expired tickets (`SessionState.is_expired`) and `SESSION_CLOSED`/`SESSION_INVALID` errors terminate reconnect loops instead of reusing stale auth.
- `MinesweeperClient.close()` idempotently closes WebSockets, clears `SessionState`, and closes `aiohttp.ClientSession`.
