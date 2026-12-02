# Architecture Overview

## 1. Frontend Stack

- **Bundling & Build**: Custom compiled/minified ES2022+ bundle (`assets/index-1064.js`, 1.2 MB) with build number `1064`, paired with `assets/vendor-1064.js` (210 KB), `assets/en-1064.js` (107 KB i18n dictionary), and `assets/styles-1064.css` (390 KB). No public `.map` source maps are exposed (`HTTP 404`).
- **UI & Libraries**: jQuery + Bootstrap v3.3.7 (`"3.3.7"`, `glyphicon`, `.modal()`, `.popover()`, `.tooltip()`) + Socket.IO client (Engine.IO `protocol:5`, v3/v4 migration era).
- **Rendering**: Custom component/block lifecycle (`b.r195([...])`) with jQuery DOM construction and `history.pushState` / `replaceState` SPA routing (`r202`).
- **PWA**: `assets/en.webmanifest` (`display: "standalone"`) and `assets/browserconfig.xml`.

## 2. Backend & Distributed Node Topology

Extracted from `fe.a93.production` in `assets/index-1064.js` (see `protocol/websocket/topology.json`):

| Role | Nodes | Port Range | Routing / Usage |
| :--- | :---: | :---: | :--- |
| `main` | `main1` – `main10` (10) | `3001` – `3010` | Sharded by `1 + userId % 10`; 222 RPC controllers |
| `assist` | `assist1` – `assist10` (10) | `3101` – `3110` | Sharded by `1 + (id ?? rand) % 10` |
| `http` | `http1` – `http4` (4) | `3201` – `3204` | HTTP origin nodes (`http1.minesweeper.online/ping` 301-redirects to `minesweeper.online/ping`) |
| `worker` | `worker1` (1) | `4001` | Background worker node |
| `watcher` | `watcher1` (1) | `7001` | Live game spectating & queue (5 RPC controllers) |
| `chat` | `chat1` (1) | `8001` | Realtime chat (13 RPC controllers) |
| `hint` | `hint1` – `hint4` (4) | `8501` – `8504` | Sharded by `1 + userId % 4`; solver/hint service (1 RPC controller) |
| `factory` | `factory1` – `factory4` (4) | `9001` – `9004` | Board/task factory nodes |
| `command` | `command1` (1) | `0` | Internal command node |
| `game` | 40 regional instances | `443` | Low-latency gameplay nodes (`lon2`, `ams2`, `par1`, `mad3`, `fran2/3`, `stock2`, `war2/3`, `rig1`, `mos4`, `nsb1`, `seat3`, `los2/3`, `chic2/3`, `dal2/3`, `new1/2`, `atl1`, `miam1`, `sanp3`, `tel3`, `mum2`, `hong5`, `sing2/3`, `tok2/3/4`, `seo5/2/3`, `syd2`, `joh2`, `tor1/2`, `sant1`) |

All external client connections go through `nginx` over HTTPS/WSS on port `443` (`wss://<node>.minesweeper.online/mine-websocket`).

## 3. External Services Referenced

Observed in `assets/index-1064.js`:
- **Analytics & Ads**: `www.googletagmanager.com/gtag/js`, `pagead2.googlesyndication.com/pagead/js/adsbygoogle.js`, `hb.vntsm.com/v4/live/vms/sites/minesweeper.online/index.js`
- **Payments**: `paypal.com` / `paypalobjects.com`, Stripe, WeChat, Boosty (`boosty.to/minesweeper_online`), Crypto (USDT TRC20)
- **Community / Tournaments**: Discord (`discord.com/invite/cNpXQ9SfH5`), Challonge, Scoreganizer, IMESA, MineMasters
