# Security Observations

All observations below are strictly passive and derived from HTTP response headers, public assets, and client-side code.

## 1. HTTP Response Headers

Observed on `https://minesweeper.online/` ([homepage_headers.txt](../../evidence/LIVE_VERIFIED/homepage_headers.txt)) and `/authorize` ([authorize_headers.txt](../../evidence/LIVE_VERIFIED/authorize_headers.txt)):
- `server: nginx`
- `cache-control: no-store` is set on `/authorize` and `/mine-websocket/` polling handshake.
- **Missing Standard Security Headers** (not observed in `homepage_headers.txt` or `authorize_headers.txt`):
  - `Strict-Transport-Security` (HSTS)
  - `Content-Security-Policy` (CSP)
  - `X-Frame-Options`
  - `X-Content-Type-Options`
  - `Referrer-Policy`

## 2. Cookies & Session Handling

- `connect.sid` is set with `Path=/; HttpOnly`, but **without** `Secure` or explicit `SameSite` attributes in the observed `Set-Cookie` headers.
- Application `session` token is persisted in `localStorage["_session"]`, making it accessible to any same-origin JavaScript (standard XSS impact consideration).
- No CSRF tokens (`csrf` / `xsrf`) are used because state-changing operations occur over Socket.IO authenticated by `{ ticket, session }` rather than cookie-authenticated HTTP POSTs.

## 3. CORS Behavior

- `https://main1.minesweeper.online/ping` and `https://main1.minesweeper.online/mine-websocket/?EIO=4&transport=polling` return `access-control-allow-origin: *` (required for cross-subdomain requests from `minesweeper.online` to `*.minesweeper.online`, though `*` permits any origin).

## 4. Client-Exposed Metadata

- `assets/index-1064.js` exposes the full internal/production node map (`fe.a93.production`, including internal port numbers `3001`–`9004`), client-side admin/moderation route definitions (`/admin/{userId}`, `/royale-admin`, `/anti-cheat-log/{userId}`), and a developer debug helper gated by `A.G21.indexOf(u.u25.id) != -1 || Ee.e61 == "development"`.
- No public `.map` source maps are exposed (`HTTP 404`).
- All sensitive tokens/cookies were redacted from `evidence/` before saving.
