# Server Role Mapping

Extracted from `fe`, `y.g187()`, and `js` in [../assets/index-1064.js](../../assets/index-1064.js) and stored in [analysis/CONTROLLER_ROLE_MAP.json](../../protocol/analysis/CONTROLLER_ROLE_MAP.json).

## 1. Client-Routed Roles (5)

| Role | Controller Count | Node Selection (`y.g187` / `fe`) | Transport | Runtime-Verified Nodes |
| :--- | :---: | :--- | :--- | :--- |
| `main` | **222** | `fe.g302(u.u25.id)` -> `main{1 + userId % 10}` | `wss://<node>.minesweeper.online/mine-websocket` | `main5`, `main7` |
| `chat` | **13** | Static `"chat1"` | `wss://chat1.minesweeper.online/mine-websocket` | `chat1` |
| `game` | **9** | Explicit node parameter passed to `y.r188(node, api)` (regional server) | `wss://<node>.minesweeper.online/mine-websocket` | `lon2` |
| `watcher` | **5** | Static `"watcher1"` | `wss://watcher1.minesweeper.online/mine-websocket` | `watcher1` |
| `hint` | **1** | `fe.g304(u.u25.id)` -> `hint{1 + userId % 4}` | `wss://<node>.minesweeper.online/mine-websocket` | Static-only |

## 2. Shared Authorization & Transport

- Every role connection uses the **same Socket.IO path** (`/mine-websocket`) and **same auth handshake** (`{ ticket: u.t56, session: u.s149 }`), verified across `main5`, `main7`, `chat1`, `watcher1`, and `lon2`.
- Controllers declare a static `role` property; `y.r188()` routes the call to the socket for that role (or explicit `game` node).
- Configured backend-only roles in `fe.a93.production` (`assist`, `http`, `worker`, `factory`, `command`) have **0** client-routed WS controllers.
