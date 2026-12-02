# Protocol Compatibility

## Supported (evidence-backed)
- Engine.IO v4 + Socket.IO v5 WebSocket transport (`/mine-websocket`, `EIO=4&transport=websocket`).
- RPC framing `[controller, req, reqId, clientVersion]`, response correlation by `reqId`, `ApiEvent`/`SkipEvent`.
- Role endpoint mapping (STATIC_VERIFIED): `main=main1+(userId%10)`, `hint=hint1+(userId%4)`, `chat=chat1`, `watcher=watcher1`, `game` requires explicit selected node.
- Game server catalog from `fe.a93[production|development]` (STATIC_VERIFIED). User-selectable game nodes: `role=="game" && continent!=null`; `continent:null` are extra instances, not independent selectable regions.
- `_best` selection (STATIC_VERIFIED): geo rank by haversine with `distanceFactor`/`cnDistanceFactor`, staggered probes every 5s, first successful probe wins. Ping: `GET https://{node}.minesweeper.online/ping`, timeout 6s, body `"OK"`.
- Instance resolution (STATIC_VERIFIED): `[parent, ...extraInstances].filter(!maintenanceFor).userId % len`.
- Server change (STATIC_VERIFIED): frontend stores preference and navigates home (`/`); no fake server-change RPC observed.
- Safety guards: no automatic resend for ambiguous/auth state-changing flows; no automatic failover for identity-bound roles; no switch on pending RPCs.

## Unknown / Not Claimed
- Session/ticket portability across game nodes/roles: **UNKNOWN**. SDK does not assume portability.
- Backend contract for `maintenanceFor`, `useCache`, per-port routing, `/servers` route behavior: **UNKNOWN**.
- All `_best` probes failed behavior: observed code has no explicit final fallback branch; SDK returns `fallback_required=True` and does not guess.
- Assist/factory/http/worker/command runtime role routing beyond topology presence: **UNKNOWN** (resolver returns explicit UNKNOWN).

## Not Supported / Unsafe
- Automatic identity-bound failover (`main`, `hint`).
- Implicit server change by fabricating RPCs.
- Session file mutation by server selection.
- OTP auto-resubmit on ambiguous verify timeout.
